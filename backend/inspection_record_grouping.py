from table_order import GROUPS, ordering


def monthly_record_cte(where_clause, sort_by=None):
    """Group only records already admitted by permission and user filters."""
    # Only count individual problems for the one sort that needs them.
    extra = aggregate = ''
    if sort_by == 'station':
        extra = ', s.station_name'
        aggregate = ', MAX(station_name) AS station_name'
    elif sort_by == 'count':
        extra = """, (SELECT COUNT(*) FROM issues i WHERE i.inspection_id=ins.id
                       AND COALESCE(i.audit_status,'pending') <> 'rejected') AS n"""
        aggregate = ', SUM(n) AS issue_total'
    return f"""
        matched_records AS (
            SELECT ins.id, ins.station_id, ins.inspection_date,
                   DATE_TRUNC('month', ins.inspection_date) AS record_month {extra}
            FROM inspections ins
            JOIN stations s ON ins.station_id = s.id
            JOIN inspection_tables t ON ins.inspection_table_id = t.id
            {where_clause}
        ),
        monthly_groups AS (
            SELECT station_id, record_month, MAX(inspection_date) AS latest_date,
                   MAX(id) AS latest_id {aggregate}
            FROM matched_records
            GROUP BY station_id, record_month
        )
    """


def monthly_record_page_cte(where_clause, source=None):
    order = ordering(source, GROUPS, 'latest_date DESC, latest_id DESC')
    return monthly_record_cte(where_clause, (source or {}).get('sort_by')) + f""",
        selected_groups AS (
            SELECT station_id, record_month, ROW_NUMBER() OVER (ORDER BY {order}) AS group_order
            FROM monthly_groups ORDER BY group_order
            LIMIT %s OFFSET %s
        ),
        filtered_ids AS (
            SELECT record.id, selected.group_order FROM matched_records record
            JOIN selected_groups selected
              ON record.station_id = selected.station_id
             AND record.record_month IS NOT DISTINCT FROM selected.record_month
        )
    """

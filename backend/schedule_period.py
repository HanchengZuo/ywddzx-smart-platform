"""Shared calendar boundaries for the scheduling boards and progress map."""
from datetime import date, timedelta
from schedule_common import today


def period(source, as_of=None):
    as_of = as_of or today()
    mode = source.get('mode', 'offline')
    if mode not in ('offline', 'annual', 'online'):
        raise ValueError('请选择现场、计量或视频检查。')

    def number(key, default, low, high):
        value = source.get(key, default)
        if isinstance(value, bool) or not str(value).isdigit() or not low <= int(value) <= high:
            raise ValueError('年份须为2000至2100年，季度为1至4，月份为1至12。')
        return int(value)

    year = number('year', as_of.year, 2000, 2100)
    if mode == 'annual':
        if any(source.get(key) not in (None, '') for key in ('quarter', 'month')):
            raise ValueError('计量检查按年度统计，请只选择年份。')
        start, end = date(year, 1, 1), date(year + 1, 1, 1)
        return dict(mode=mode, year=year, annual=1, label=f'{year}年',
                    date_from=start.isoformat(), date_to=(end-timedelta(days=1)).isoformat()), start, end
    if mode == 'offline':
        if source.get('month') not in (None, ''):
            raise ValueError('现场检查按季度统计，请选择年份和季度。')
        selected = number('quarter', (as_of.month-1)//3+1, 1, 4)
        month = (selected-1)*3+1
        start = date(year, month, 1)
        end = date(year+1, 1, 1) if selected == 4 else date(year, month+3, 1)
        label = f'{year}年第{selected}季度'
    else:
        if source.get('quarter') not in (None, ''):
            raise ValueError('视频检查按月统计，请选择年份和月份。')
        selected = number('month', as_of.month, 1, 12)
        start = date(year, selected, 1)
        end = date(year+1, 1, 1) if selected == 12 else date(year, selected+1, 1)
        label = f'{year}年{selected}月'
    return dict(mode=mode, year=year, **{'quarter' if mode == 'offline' else 'month': selected},
                label=label, date_from=start.isoformat(), date_to=(end-timedelta(days=1)).isoformat()), start, end


def field_mode(mode):
    return 'offline' if mode == 'annual' else mode

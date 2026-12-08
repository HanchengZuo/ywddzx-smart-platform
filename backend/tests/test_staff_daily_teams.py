"""Daily grouping and manual history tests; PostgreSQL is isolated by schema."""
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch
from flask import Flask
from staff_daily_teams import adjust_preview, field_team, random_teams
from staff_daily_team_http import excluded_reason, register_staff_daily_teams
from tests import test_staff_scheduling as staff_tests
from staff_availability import EDIT, VIEW, STAFF


class DailyTeamAlgorithmTests(unittest.TestCase):
    def people(self, students=18):
        managers = [dict(id=i+1, display_name=name, position='管理人员', has_driving_permit=True) for i, name in enumerate(['吕泽昆', '韩叙', '芦斌'])]
        return managers + [dict(id=i+10, display_name=f'学生{i}', position='大学生') for i in range(students)]

    def test_random_split_and_leader_sizes_are_balanced_and_reproducible(self):
        people = self.people()
        assignments = random_teams(people, {'1':'offline', '2':'offline', '3':'online'}, 'same-seed')
        self.assertEqual(assignments, random_teams(people, {'1':'offline', '2':'offline', '3':'online'}, 'same-seed'))
        students = [p for p in assignments if p['position'] == '大学生']
        self.assertEqual(sum(p['mode'] == 'offline' for p in students), 9)
        self.assertEqual(len({p['id'] for p in assignments}), 21)
        counts = [sum(p['leader_id'] == uid for p in students) for uid in (1,2)]
        self.assertEqual(sorted(counts), [4,5])
        self.assertTrue(all(p['group_name'] == '外勤吕泽昆组' for p in assignments if p['leader_id'] == 1))
        variants = {tuple(p['id'] for p in random_teams(people, {'1':'offline', '2':'offline', '3':'online'}, str(seed)) if p['mode']=='offline') for seed in range(10)}
        self.assertGreater(len(variants), 1)

    def test_odd_counts_no_leader_constraints_and_missing_choices(self):
        result = random_teams(self.people(5), {'1':'offline', '2':'offline', '3':'online'}, 'odd')
        self.assertEqual(sum(p['mode']=='offline' for p in result if p['position']=='大学生'), 4)
        self.assertEqual(sorted(sum(p['leader_id']==uid for p in result) for uid in (1,2)), [3,3])
        scarce = random_teams(self.people(1), {'1':'offline', '2':'offline', '3':'online'}, 'scarce')
        self.assertEqual(sorted(sum(p['leader_id']==uid for p in scarce) for uid in (1,2)), [1,2])
        result = random_teams(self.people(), {'1':'online','2':'online','3':'online'}, 'video')
        self.assertTrue(all(p['mode'] == 'online' and p['leader_id'] is None for p in result))
        with self.assertRaises(ValueError): random_teams(self.people(), {}, 'missing')
        with self.assertRaises(ValueError): random_teams(self.people(), {'1':'no','2':'offline','3':'online'}, 'invalid')
        people = self.people(5)
        people[3]['station_modes'] = ['offline']
        with self.assertRaises(ValueError): random_teams(people, {'1':'online','2':'online','3':'online'}, 'leader')
        result = random_teams(people, {'1':'offline','2':'offline','3':'online'}, 'fixed')
        self.assertEqual(next(p for p in result if p['id']==10)['mode'], 'offline')

    def test_history_ranks_opposite_duty_without_a_field_team_cap(self):
        people = self.people(8)
        history = {uid: dict(offline=7, online=1) if uid<14 else dict(offline=1, online=7) for uid in range(10,18)}
        result = random_teams(people, {'1':'offline','2':'online','3':'online'}, 'history', history)
        self.assertEqual({p['id'] for p in result if p['mode']=='offline'}, {1,14,15,16,17})
        people = [dict(p, has_driving_permit=p['id']==10) for p in people]
        result = random_teams(people, {'1':'offline','2':'online','3':'online'}, 'history', history)
        self.assertIn(10, {p['id'] for p in result if p['mode']=='offline'})
        larger = random_teams(self.people(18), {'1':'offline','2':'online','3':'online'}, 'larger')
        self.assertEqual(sum(p['leader_id']==1 for p in larger), 10)

    def test_no_authentication_never_opens_database(self):
        app=Flask(__name__); connect=MagicMock()
        register_staff_daily_teams(app, connect=connect, has_permission=lambda *_:True)
        self.assertEqual(app.test_client().get('/api/staff-availability/today-inspection').status_code,401)
        self.assertEqual(app.test_client().post('/api/staff-availability/today-inspection').status_code,401)
        self.assertEqual(app.test_client().get('/api/staff-availability/student-leaders').status_code,401)
        self.assertEqual(app.test_client().put('/api/staff-availability/student-leaders').status_code,401)
        connect.assert_not_called()

    def test_excluded_reasons_distinguish_busy_unknown_and_account_binding(self):
        person = dict(id=1, available=False, reason='')
        self.assertEqual(excluded_reason(person), '没空')
        self.assertEqual(excluded_reason({**person,'reason':'培训'}), '没空（培训）')
        self.assertEqual(excluded_reason({**person,'available':None}), '未确认有空或没空')
        self.assertEqual(excluded_reason({**person,'id':None,'available':True}), '账号未唯一匹配')
        self.assertEqual(excluded_reason({**person,'id':None}), '没空；账号未唯一匹配')

    def test_preview_choices_only_move_students_to_existing_field_leaders_or_video(self):
        people = [dict(p,available=True) for p in self.people(4)]
        base = random_teams(people,{'1':'offline','2':'offline','3':'online'},'preview')
        student = next(p for p in base if p['position']=='大学生' and p['mode']=='offline')
        target = 1 if student['leader_id']!=1 else 2
        adjusted = adjust_preview(people,base,{str(student['id']):target})
        self.assertEqual(next(p for p in adjusted if p['id']==student['id'])['leader_id'],target)
        video = adjust_preview(people,adjusted,{str(student['id']):None})
        self.assertEqual(next(p for p in video if p['id']==student['id'])['mode'],'online')
        self.assertEqual({p['id'] for p in adjusted},{p['id'] for p in base})
        self.assertEqual(next(p for p in base if p['id']==student['id'])['leader_id'],student['leader_id'])
        for bad in (None,[],{str(student['id']):True},{'1':2},{str(student['id']):3},{str(student['id']):999},{'0'+str(student['id']):2}):
            with self.assertRaises(ValueError): adjust_preview(people,base,bad)


@unittest.skipUnless(os.getenv('INSPECTION_SCHEDULE_DB_TEST') == '1', 'isolated database opt-in')
class DailyTeamDatabaseTests(unittest.TestCase):
    setUp_base=staff_tests.StaffDatabaseTests.setUp_base
    connect=staff_tests.StaffDatabaseTests.connect
    tearDown=staff_tests.StaffDatabaseTests.tearDown
    availability=staff_tests.StaffDatabaseTests.availability
    record=staff_tests.StaffDatabaseTests.record
    save=staff_tests.StaffDatabaseTests.save

    def setUp(self):
        staff_tests.StaffDatabaseTests.setUp(self)
        self.cur.execute('DELETE FROM staff_daily_teams'); self.admin.commit()
        register_staff_daily_teams(self.client.application, connect=self.connect, has_permission=lambda _, actor,key:key in self.permissions)
        self.cur.execute("INSERT INTO users VALUES(6,'lu','芦斌','supervisor_manager','active')")
        names=['陈中磊','程镇林','葛心玉','侯明敖','姜傲云','吕雪儿','彭思宇','束紫荆','王涛','王昕怡']
        for uid,name in enumerate(names,10):
            self.cur.execute("INSERT INTO users VALUES(%s,%s,%s,'supervisor','active')", (uid,f'student{uid}',name))
        self.admin.commit()
        for name in ['步雪琼','孔德辰','芦斌',*names]:
            self.assertEqual(self.availability(name=name).status_code,200)
        for name, _ in STAFF:
            if name not in ['步雪琼','孔德辰','芦斌',*names]:
                self.assertEqual(self.availability(name=name, available=False).status_code,200)
        self.body=dict(day='2026-10-19',revision=0,manager_modes={'2':'offline','3':'offline','6':'online'})

    def post(self, action='preview', **extra):
        return self.client.post('/api/staff-availability/today-inspection',json={**self.body,'action':action,**extra})

    def confirm(self, *, spare_seats=()):
        preview=self.post(); self.assertEqual(preview.status_code,200,preview.json)
        moves = [dict(person_id=next(p['id'] for g in preview.json['groups'] if g['leader_id']==leader
                                     for p in g['members'] if p['position']=='大学生'), leader_id=None)
                 for leader in spare_seats]
        result=self.post('confirm',token=preview.json['token'],seed=preview.json['seed'],moves=moves)
        self.assertEqual(result.status_code,200,result.json)
        return result

    def test_student_leadership_shares_permission_persists_and_preserves_saved_dispatch(self):
        url = '/api/staff-availability/student-leaders'
        choices = {'2':'online','3':'online','6':'online','10':'offline'}
        self.assertEqual(self.post(manager_modes=choices).status_code,400)
        for key in (VIEW, EDIT):
            self.permissions.discard(key)
            self.assertEqual(self.client.get(url).status_code,403)
            self.assertEqual(self.client.put(url,json=dict(id=10,enabled=True)).status_code,403)
            self.permissions.add(key)
        self.assertEqual(self.client.put(url,json=dict(id=2,enabled=True)).status_code,400)
        self.assertEqual(self.client.put(url,json=dict(id=10,enabled='true')).status_code,400)
        self.assertFalse(any(p['staff_student_leader'] for p in self.client.get(url).json['students']))
        self.cur.execute('UPDATE users SET has_driving_permit=true WHERE id=10')
        self.admin.commit()
        self.assertEqual(self.client.put(url,json=dict(id=10,enabled=True)).status_code,200)
        self.assertTrue(next(p for p in self.client.get(url).json['students'] if p['id']==10)['staff_student_leader'])
        preview=self.post(manager_modes=choices)
        self.assertEqual(preview.status_code,200,preview.json)
        self.assertTrue(any(g['name']=='外勤陈中磊组' for g in preview.json['groups']))
        self.assertFalse(any(g['mode']=='offline' for g in self.post(manager_modes={**choices,'10':'auto'}).json['groups']))
        saved=self.post('confirm',manager_modes=choices,token=preview.json['token'],seed=preview.json['seed'])
        self.assertEqual(saved.status_code,200,saved.json)
        group=next(g for g in saved.json['groups'] if g['leader_id']==10)
        ids=[p['id'] for p in group['members']]
        self.assertEqual(field_team(self.cur,date(2026,10,19),ids)['leader_id'],10)
        self.admin.commit()
        self.assertEqual(self.client.put(url,json=dict(id=10,enabled=False)).status_code,200)
        self.cur.execute('SELECT enabled FROM staff_student_leader_events ORDER BY id')
        self.assertEqual([r['enabled'] for r in self.cur.fetchall()],[True,False])
        current=self.client.get('/api/staff-availability/today-inspection').json
        self.assertEqual(current['revision'],saved.json['revision'])
        self.assertEqual(next(g for g in current['groups'] if g['leader_id']==10),group)
        self.assertEqual(field_team(self.cur,date(2026,10,19),ids)['leader_id'],10)
        self.admin.commit()
        stale=self.post('apply',source='current',revision=current['revision'],token=saved.json['current_token'])
        self.assertEqual(stale.status_code,409,stale.json)
        self.assertEqual(self.post(revision=current['revision'],manager_modes=choices).status_code,400)
        self.assertEqual(self.availability(name='陈中磊',available=False).status_code,200)
        updated=self.client.get('/api/staff-availability/today-inspection').json
        self.assertFalse(any(g['leader_id']==10 for g in updated['groups']))
        self.assertTrue(set(ids)-{10} <= {p['id'] for g in updated['groups'] if g['mode']=='online' for p in g['members']})

    def test_rotation_combines_field_dispatch_and_records_without_counting_video_dispatch(self):
        self.record(table=1, inspector=10, day='2026-10-15')
        self.record(table=1, inspector=10, day='2026-10-15')
        self.record(table=7, inspector=10, day='2026-10-16', completion='待检查人确认')
        self.record(table=7, inspector=11, day='2026-10-16')
        self.record(table=1, inspector=11, day='2026-10-19')
        self.cur.execute("""INSERT INTO inspection_schedule_tasks(mode,year,period_number,column_key,station_id,station_name,table_id,
            table_name,user_id,team_ids,scheduled_date,period_start,created_at)
            VALUES('offline',2026,4,'odor',1,'测试站',1,'现场表',12,'[10,12]','2026-10-15','2026-10-01','2026-10-15'),
            ('offline',2026,4,'odor',2,'另一站',1,'现场表',13,'[13]','2026-10-15','2026-10-01','2026-10-15'),
            ('offline',2026,4,'odor',1,'测试站',1,'现场表',10,'[10,12]','2026-10-15','2026-10-01','2026-10-15'),
            ('offline',2026,4,'financial',1,'测试站',2,'现场表',12,'[10,12]','2026-10-15','2026-10-01','2026-10-15'),
            ('online',2026,10,'safety_video',2,'另一站',7,'视频表',13,'[13]','2026-10-16','2026-10-01','2026-10-15'),
            ('offline',2026,4,'financial',2,'另一站',2,'现场表',11,'[11]','2026-10-20','2026-10-01','2026-10-15'),
            ('offline',2026,1,'metering_video',1,'测试站',7,'计量视频',2,'[2]','2026-10-13','2026-01-01','2026-10-13')""")
        self.admin.commit()
        result=self.post(manager_modes={'2':'offline','3':'online','6':'online'})
        self.assertEqual(result.status_code,200,result.json)
        rotation=result.json['rotation']
        self.assertTrue(rotation['ran'])
        self.assertEqual(rotation['end'],'2026-10-18')
        rows={row['id']:row for row in rotation['people']}
        self.assertEqual((rows[10]['offline'],rows[10]['online'],rows[10]['preferred'],rows[10]['proposed']),(1,0,'online','online'))
        self.assertEqual((rows[11]['offline'],rows[11]['online'],rows[11]['preferred']),(0,1,'offline'))
        self.assertEqual(rows[10]['dispatch_only'],0)
        self.assertEqual((rows[12]['offline'],rows[12]['dispatch_only']),(1,1))
        self.assertEqual((rows[13]['offline'],rows[13]['online'],rows[13]['dispatch_only']),(1,0,1))
        self.assertEqual((rows[2]['offline'],rows[2]['dispatch_only'],rows[2]['preferred']),(1,1,'online'))
        self.record(table=1, inspector=10, day='2026-10-14')
        adopted=self.post('confirm',manager_modes={'2':'offline','3':'online','6':'online'},
                          seed=result.json['seed'],token=result.json['token'])
        self.assertEqual(adopted.status_code,409,adopted.json)

    def test_rotation_uses_historical_roster_and_legacy_cells_but_not_unassigned_groups(self):
        self.cur.execute("""INSERT INTO inspection_schedule_tasks(mode,year,period_number,column_key,station_id,station_name,
            table_id,table_name,user_id,team_ids,scheduled_date,period_start,created_at,status,cancelled_at)
            VALUES('offline',2026,4,'odor',1,'测试站',1,'现场表',2,'[2]','2026-10-12','2026-10-01','2026-10-10','cancelled','2026-10-11'),
            ('offline',2026,4,'odor',1,'测试站',1,'现场表',3,'[3]','2026-10-12','2026-10-01','2026-10-10','cancelled','2026-10-13'),
            ('offline',2026,4,'odor',1,'测试站',1,'现场表',6,'[6]','2026-10-12','2026-10-01','2026-10-10','expired',NULL)""")
        self.cur.execute("""INSERT INTO inspection_schedule_cells(mode,year,period_number,station_id,column_key,inspector_ids,revision,scheduled_date)
            VALUES('offline',2026,4,1,'odor','[2,3]',1,'2026-10-13'),
                  ('online',2026,10,1,'safety_video','[2]',1,'2026-10-14')""")
        self.cur.execute("""INSERT INTO staff_daily_teams(day,assignments,revision) VALUES('2026-10-14',
            '[{"id":2,"mode":"offline","leader_id":2,"group_name":"外勤测试组","position":"管理人员","display_name":"步雪琼"}]',1)""")
        self.admin.commit()
        settings=self.client.get('/api/staff-availability/today-inspection')
        self.assertEqual(settings.status_code,200,settings.json)
        rows={row['id']:row for row in settings.json['rotation']['people']}
        self.assertEqual((rows[2]['offline'],rows[2]['online'],rows[2]['dispatch_only']),(1,0,1))
        self.assertEqual((rows[3]['offline'],rows[3]['dispatch_only']),(2,2))
        self.assertEqual((rows[6]['offline'],rows[6]['dispatch_only']),(1,1))
        self.confirm()
        current=self.client.get('/api/staff-availability/today-inspection').json
        response=self.post('apply',revision=current['revision'],token=current['current_token'],source='current')
        self.assertEqual(response.status_code,200,response.json)
        self.assertFalse(response.json['rotation']['ran'])

    def test_shared_save_rejects_removed_cancel_and_station_auto_keeps_teams_together(self):
        preview=self.post().json
        self.cur.execute('SELECT count(*) AS n FROM staff_daily_teams'); self.assertEqual(self.cur.fetchone()['n'],0)
        result=self.confirm()
        self.assertEqual(len(result.json['groups']),3)
        self.assertEqual(self.post('confirm',token=preview['token'],seed=preview['seed']).status_code,409)
        board=self.client.get('/api/staff-availability?week=2026-10-19').json
        self.assertEqual(board['people'][0]['cells']['2026-10-19']['daily_assignment']['group_name'],'外勤步雪琼组')
        auto=self.client.post('/api/inspection-schedule/auto',json=dict(action='preview',day='2026-10-19')).json
        group=next(g for g in auto['groups'] if g.get('group_name')=='外勤步雪琼组')
        expected=next(g for g in result.json['groups'] if g['name']=='外勤步雪琼组')
        self.assertEqual(set(group['inspector_ids']),{p['id'] for p in expected['members']})
        response=self.post('cancel',revision=1)
        self.assertEqual(response.status_code,400,response.json)
        self.cur.execute('SELECT actor_id,after_value FROM staff_daily_team_events ORDER BY id')
        rows=self.cur.fetchall(); self.assertEqual(len(rows),1); self.assertTrue(rows[-1]['after_value']); self.assertEqual(rows[-1]['actor_id'],2)
        agenda = self.client.get('/api/my-schedule-tasks?user_id=3').json['agenda']
        self.assertEqual(agenda['field_team']['name'],'外勤步雪琼组')
        self.assertEqual({p['id'] for p in agenda['field_team']['members']},{p['id'] for p in expected['members']})
        self.actor = dict(id=3,username='lead',role='supervisor_manager')
        other = self.client.get('/api/my-schedule-tasks?user_id=2').json['agenda']['field_team']
        self.assertEqual(other['leader_id'],3)
        self.assertNotIn(2,[p['id'] for p in other['members']])
        self.assertEqual(self.availability(available=False).status_code,200)
        current=self.client.get('/api/staff-availability/today-inspection').json
        self.assertFalse(any(g['leader_id']==2 for g in current['groups']))

    def test_permissions_date_and_context_changes_block_confirmation(self):
        self.permissions.discard(EDIT)
        self.assertEqual(self.post().status_code,403)
        self.assertEqual(self.client.get('/api/staff-availability/today-inspection').status_code,200)
        self.permissions.discard(VIEW)
        self.assertEqual(self.client.get('/api/staff-availability/today-inspection').status_code,403)
        self.permissions.update({VIEW,EDIT})
        self.assertEqual(self.post(day='2026-10-20').status_code,409)
        self.assertEqual(self.post(manager_modes={}).status_code,400)
        preview=self.post().json
        self.availability(name='陈中磊',available=False,reason='出差')
        self.assertEqual(self.post('confirm',token=preview['token'],seed=preview['seed']).status_code,409)
        self.cur.execute('SELECT 1 FROM staff_daily_teams'); self.assertIsNone(self.cur.fetchone())
        with patch('staff_daily_team_http.today',return_value=date(2026,10,20)):
            self.assertEqual(self.post('confirm',token=preview['token'],seed=preview['seed']).status_code,409)

    def test_audit_failure_rolls_back_entire_plan(self):
        preview=self.post().json
        self.cur.execute('ALTER TABLE staff_daily_team_events ADD CHECK(false) NOT VALID'); self.admin.commit()
        with self.assertLogs(level='ERROR'):
            result=self.post('confirm',token=preview['token'],seed=preview['seed'])
        self.assertEqual(result.status_code,500)
        self.cur.execute('SELECT 1 FROM staff_daily_teams'); self.assertIsNone(self.cur.fetchone())

    def test_missing_today_availability_defaults_free_and_old_preview_is_rechecked(self):
        context = self.client.get('/api/staff-availability/today-inspection').json
        self.assertEqual((context['confirmed_count'], context['total_count']), (25, 25))
        preview = self.post().json
        self.cur.execute("DELETE FROM staff_availability WHERE person_name='韩叙' AND day='2026-10-19'")
        self.admin.commit()
        context = self.client.get('/api/staff-availability/today-inspection').json
        self.assertEqual(context['unconfirmed'], [])
        self.assertEqual(context['confirmed_count'], 25)
        self.assertEqual(self.post().status_code, 200)
        response = self.post('confirm', token=preview['token'], seed=preview['seed'])
        self.assertEqual(response.status_code, 409)
        self.cur.execute('SELECT 1 FROM staff_daily_teams'); self.assertIsNone(self.cur.fetchone())

    def test_preview_adjustments_save_only_on_confirm_and_retain_server_owned_participants(self):
        preview = self.post().json
        student = next(p for group in preview['groups'] if group['mode']=='offline' for p in group['members'] if p['position']=='大学生')
        leader = 2 if student['leader_id']!=2 else 3
        self.cur.execute('SELECT 1 FROM staff_daily_teams'); self.assertIsNone(self.cur.fetchone())
        payload = dict(seed=preview['seed'],token=preview['token'])
        for choices in ({'2':None},{str(student['id']):6},{str(student['id']):True},[],'invalid'):
            self.assertEqual(self.post('confirm',**payload,student_leaders=choices).status_code,400)
        self.cur.execute('SELECT 1 FROM staff_daily_teams'); self.assertIsNone(self.cur.fetchone())
        members = next(g['members'] for g in preview['groups'] if g['leader_id']==leader)
        other_students = [p for g in preview['groups'] if g['leader_id']!=leader
                          for p in g['members'] if p['position']=='大学生' and p['id']!=student['id']]
        choices = {str(p['id']):leader for p in [student]+other_students[:5-len(members)]}
        result = self.post('confirm',**payload,student_leaders=choices,user_id=1)
        self.assertEqual(result.status_code,200,result.json)
        actual = [p for group in result.json['groups'] for p in group['members']]
        self.assertEqual(next(p for p in actual if p['id']==student['id'])['leader_id'],leader)
        large_team = [p['id'] for p in actual if p['leader_id']==leader]
        self.assertEqual(len(large_team),6)
        dispatched = self.save(scheduled_date='2026-10-19',inspector_ids=large_team)
        self.assertEqual(dispatched.status_code,200,dispatched.json)
        expected_ids = {p['id'] for group in preview['groups'] for p in group['members']}
        self.assertEqual({p['id'] for p in actual},expected_ids)
        self.cur.execute('SELECT actor_id,after_value FROM staff_daily_team_events')
        event = self.cur.fetchone()
        self.assertEqual(event['actor_id'],2)
        self.assertEqual({p['id'] for p in event['after_value']},expected_ids)
        self.assertEqual(self.post('confirm',**payload,student_leaders={str(student['id']):None}).status_code,409)

    def test_adjusted_preview_still_rechecks_availability_and_rolls_back_on_audit_failure(self):
        preview = self.post().json
        student = next(p for group in preview['groups'] for p in group['members'] if p['position']=='大学生')
        payload = dict(seed=preview['seed'],token=preview['token'],student_leaders={str(student['id']):None})
        self.cur.execute('ALTER TABLE staff_daily_team_events ADD CHECK(false) NOT VALID'); self.admin.commit()
        with self.assertLogs(level='ERROR'):
            self.assertEqual(self.post('confirm',**payload).status_code,500)
        self.cur.execute('SELECT 1 FROM staff_daily_teams'); self.assertIsNone(self.cur.fetchone())
        self.availability(name=student['display_name'],available=False)
        self.assertEqual(self.post('confirm',**payload).status_code,409)

    def test_excluded_busy_label_is_returned_without_misleading_unconfirmed_wording(self):
        self.availability(name='步雪琼',available=False)
        self.availability(name='孔德辰',available=False,reason='出差')
        response = self.client.get('/api/staff-availability/today-inspection')
        people = {p['name']:p['reason'] for p in response.json['excluded']}
        self.assertEqual(people['步雪琼'],'没空')
        self.assertEqual(people['孔德辰'],'没空（出差）')

    def test_concurrent_confirmations_only_commit_once(self):
        preview=self.post().json
        body={**self.body,'action':'confirm','token':preview['token'],'seed':preview['seed']}
        def confirm_once():
            return self.client.application.test_client().post('/api/staff-availability/today-inspection',json=body).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses=list(pool.map(lambda _:confirm_once(), range(2)))
        self.assertEqual(sorted(statuses),[200,409])
        self.cur.execute('SELECT count(*) AS n FROM staff_daily_team_events'); self.assertEqual(self.cur.fetchone()['n'],1)

    def test_station_confirmation_dispatches_saved_teams_together(self):
        saved=self.confirm().json
        auto=self.client.post('/api/inspection-schedule/auto',json=dict(action='preview',day='2026-10-19')).json
        result=self.client.post('/api/inspection-schedule/auto',json=dict(action='confirm',day='2026-10-19',token=auto['token']))
        self.assertEqual(result.status_code,200,result.json)
        for group in auto['groups']:
            expected=next(g for g in saved['groups'] if g['name']==group['group_name']) if group['mode']=='offline' else dict(members=[group['person']])
            self.cur.execute('SELECT inspector_ids FROM inspection_schedule_cells WHERE station_id=%s AND mode=%s', (group['station_id'],group['mode']))
            self.assertTrue(all(set(r['inspector_ids'])=={p['id'] for p in expected['members']} for r in self.cur.fetchall()))

    def test_unavailable_team_member_never_causes_partial_or_unled_station_dispatch(self):
        saved=self.confirm().json
        affected=next(g for g in saved['groups'] if any(p['id']==10 for p in g['members']))
        self.cur.execute("UPDATE users SET account_status='disabled' WHERE id=10"); self.admin.commit()
        response=self.client.post('/api/inspection-schedule/auto',json=dict(action='preview',day='2026-10-19'))
        self.assertEqual(response.status_code,200,response.json)
        self.assertNotIn(affected['name'],[g.get('group_name') for g in response.json['groups']])

    def test_history_with_actual_is_locked_and_only_unrecorded_history_can_be_supplemented(self):
        record=self.record(day='2026-10-16',inspector=2)
        response=self.availability(day='2026-10-16',history_status='online')
        self.assertEqual(response.status_code,409,response.json)
        cell=self.client.get('/api/staff-availability?week=2026-10-12').json['people'][0]['cells']['2026-10-16']
        self.assertIsNone(cell['history_status']); self.assertEqual(cell['actual_modes'],[dict(mode='offline',count=1)])
        self.cur.execute('SELECT inspection_table_id FROM inspections WHERE id=%s',(record,)); self.assertEqual(self.cur.fetchone()['inspection_table_id'],1)
        self.assertEqual(self.availability(day='2026-10-16',history_status='busy',reason='培训').status_code,409)
        self.assertEqual(self.availability(name='孔德辰',day='2026-10-16',history_status='online').status_code,200)
        self.assertEqual(self.availability(name='孔德辰',day='2026-10-16',history_status='auto').status_code,200)
        self.assertEqual(self.availability(history_status='online').status_code,400)
        self.cur.execute('SELECT after_value FROM staff_availability_events WHERE day=%s ORDER BY id DESC LIMIT 1',('2026-10-16',))
        self.assertIsNone(self.cur.fetchone()['after_value']['history_status'])

    def test_idempotent_migration_preserves_records(self):
        sql=(Path(__file__).resolve().parents[1]/'db/init/525_staff_daily_teams.sql').read_text()
        self.confirm()
        self.cur.execute(sql); self.cur.execute(sql); self.admin.commit()
        self.cur.execute('SELECT revision FROM staff_daily_teams'); self.assertEqual(self.cur.fetchone()['revision'],1)

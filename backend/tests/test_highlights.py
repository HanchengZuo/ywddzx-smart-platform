import importlib.util
import os
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
from flask import Flask
import app as api
import highlights as hl


class HighlightTests(unittest.TestCase):
    def test_multi_filters_are_exact_parameterized_and_hide_inspectors(self):
        core = MagicMock()
        core.build_issue_list_visibility_scope.side_effect = lambda *args, **kwargs: (['i.station_id=%s'], [1])
        core.should_hide_inspector_contact_info.return_value = False
        source = {'region':'["浦东","松金"]','station':'["甲站","乙站"]','table':'["现场","视频"]','inspectors':'["张三","李四"]'}
        where, params = hl.filters(core, None, {}, source)
        core.build_issue_list_visibility_scope.assert_called_once_with(None, {}, for_highlights=True)
        self.assertIn('s.region = ANY(%s)', where)
        self.assertIn('t.table_name = ANY(%s)', where)
        self.assertIn(['甲站','乙站'], params)
        self.assertIn(['张三','李四'], params)
        self.assertNotIn('张三', where)
        core.should_hide_inspector_contact_info.return_value = True
        where, params = hl.filters(core, None, {}, source)
        self.assertNotIn('u.real_name', where)
        self.assertNotIn(['张三','李四'], params)
        with self.assertRaises(ValueError): hl.filters(core,None,{}, {'region':'[123]'})

    def test_shared_visibility_predicate_and_parameterized_filters(self):
        core = MagicMock()
        core.build_issue_list_visibility_scope.return_value = (['i.station_id=%s'], [3])
        core.should_hide_inspector_contact_info.return_value = False
        where, params = hl.filters(core, None, {'id':9}, {'id':'hl10','description':"' OR 1=1",'date_from':'2026-09-01','date_to':'2026-09-09'})
        self.assertIn('i.station_id=%s', where)
        self.assertIn('HL10', params)
        self.assertNotIn("' OR 1=1", where)
        with self.assertRaises(ValueError): hl.filters(core,None,{}, {'date_from':'2026-10-01','date_to':'2026-09-01'})

    def test_audit_requires_permission_and_both_scopes(self):
        core = MagicMock()
        row = {'station_id':1,'inspection_table_id':2,'region':'浦东'}
        for failing in ('can_audit_inspection_issues','is_inspection_table_allowed_for_user','is_station_region_allowed_for_user'):
            getattr(core,failing).return_value = False
            self.assertFalse(hl.can_audit(core,None,{'id':1},row))
            getattr(core,failing).return_value = True
        self.assertTrue(hl.can_audit(core,None,{'id':1},row))

    def test_unauthenticated_api_is_rejected(self):
        with api.app.test_client() as client:
            self.assertEqual(client.get('/api/highlights').status_code,401)
            self.assertEqual(client.put('/api/highlights/1').status_code,401)
            self.assertEqual(client.delete('/api/highlights/1').status_code,401)

    def test_current_inspector_lock_and_explicit_management_permissions(self):
        core = SimpleNamespace(**vars(api))
        core.can_view_all_inspection_issues = lambda *a: True
        core.can_view_region_inspection_issues = lambda *a: False
        core.is_inspection_table_allowed_for_user = lambda *a: True
        core.is_station_region_allowed_for_user = lambda *a: True
        row = dict(inspector_id=2,submitted_by=3,station_id=1,inspection_table_id=1,region='浦东',audit_status='pending')
        caps = dict(edit=False,delete=False,change=False)
        self.assertFalse(hl.operation_permissions(core,None,{'id':3},row,caps=caps)['can_edit'])
        self.assertTrue(hl.operation_permissions(core,None,{'id':2},row,caps=caps)['can_delete'])
        self.assertTrue(hl.operation_permissions(core,None,{'id':2},row,caps=caps)['can_edit'])
        self.assertFalse(hl.operation_permissions(core,None,{'id':3},row,caps=caps)['can_delete'])
        self.assertFalse(hl.operation_permissions(core,None,{'id':2},dict(row,audit_status='approved'),caps=caps)['can_edit'])
        self.assertTrue(hl.operation_permissions(core,None,{'id':3},dict(row,audit_status='approved'),caps=dict(edit=True,delete=True,change=True))['can_delete'])
        core.is_station_region_allowed_for_user = lambda *a: False
        self.assertFalse(hl.operation_permissions(core,None,{'id':3},row,caps=dict(edit=True,delete=True,change=True))['can_edit'])


@unittest.skipUnless(os.getenv('ISSUE_LIFECYCLE_DB_TEST') == '1','local database opt-in')
class HighlightDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.conn = api.get_db_connection(); self.cur = self.conn.cursor()
        self.cur.execute('''CREATE TEMP TABLE users(id INTEGER PRIMARY KEY, real_name TEXT, phone TEXT, username TEXT);
          CREATE TEMP TABLE stations(id INTEGER PRIMARY KEY, region TEXT, station_name TEXT, station_manager_name TEXT, station_manager_phone TEXT);
          CREATE TEMP TABLE inspection_tables(id INTEGER PRIMARY KEY, table_name TEXT);
          SET LOCAL search_path TO pg_temp;
          INSERT INTO users VALUES(1,'管理员','100','root'),(2,'检查人','200','inspector'),(3,'站长','300','manager');
          INSERT INTO stations VALUES(1,'浦东','甲站','站长','300'),(2,'松金','乙站','乙站长','400');
          INSERT INTO inspection_tables VALUES(1,'现场'),(2,'视频');''')
        spec = importlib.util.spec_from_file_location('hl_migration',Path(__file__).parents[1]/'migrations/versions/20260909_001_highlights.py')
        migration = importlib.util.module_from_spec(spec); spec.loader.exec_module(migration)
        with patch.object(migration.op,'execute',side_effect=self.cur.execute):
            migration.upgrade(); migration.upgrade()
        self.user = {'id':1,'username':'root','role':'root','real_name':'管理员'}
        namespace = dict(vars(api))
        namespace.update(get_current_request_user=lambda:self.user,
            get_user_by_id=lambda cur,uid: {'id':uid,'role':'supervisor'} if uid==2 else None,
            get_db_connection=lambda:SimpleNamespace(cursor=self.conn.cursor,commit=lambda:None,rollback=lambda:None),
            close_db_resources=lambda *args:None, save_uploaded_file=lambda *args:'/issues/test.jpg',
            remove_storage_file=lambda *args:None)
        self.app = Flask('highlight_tests'); hl.register_highlights(self.app,namespace)
        self.client = self.app.test_client()
        def permissions(cur,user):
            if user['role']=='root': return {key:True for key in api.PERMISSION_KEYS}
            return {'view_own_inspection_issues':True}
        self.patch = patch('app.get_effective_permissions',side_effect=permissions); self.patch.start()

    def tearDown(self):
        self.patch.stop(); self.conn.rollback(); self.conn.close()

    def create(self, station=1, table=1):
        return self.client.post('/api/highlights',data={'station_id':str(station),'inspection_table_id':str(table),'inspector_id':'3',
            'description':'值得推广的做法','photo':(BytesIO(b'photo'),'photo.jpg')})

    def revision(self):
        self.cur.execute('SELECT xmin::text AS revision FROM inspection_highlights WHERE id=1')
        return self.cur.fetchone()['revision']

    def test_edit_delete_and_associated_audits(self):
        self.create()
        response = self.client.put('/api/highlights/1',data={'expected_revision':self.revision(),'description':'新的亮点内容','photo':(BytesIO(b'new'),'new.jpg')})
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(self.client.get('/api/highlights').json['items'][0]['description'],'新的亮点内容')
        self.assertEqual(self.client.put('/api/highlights/1',json={'expected_revision':'stale','description':'冲突'}).status_code,409)
        self.assertEqual(self.client.put('/api/highlights/1',json={'expected_revision':self.revision(),'standard_id':3}).status_code,400)
        self.assertEqual(self.client.delete('/api/highlights/1',json={'expected_revision':self.revision()}).status_code,200)
        self.cur.execute('SELECT count(*) AS n FROM inspection_highlight_audits')
        self.assertEqual(self.cur.fetchone()['n'],0)
        self.assertEqual(self.client.get('/api/highlights').json['total'],0)

    def test_creator_can_only_edit_pending_and_cannot_spoof_manager(self):
        self.create()
        self.cur.execute('UPDATE inspection_highlights SET inspector_id=2 WHERE id=1')
        self.user={'id':2,'role':'supervisor','username':'inspector'}
        self.assertEqual(self.client.put('/api/highlights/1',json={'description':'自己的待审核亮点','expected_revision':self.revision()}).status_code,200)
        self.cur.execute("UPDATE inspection_highlights SET audit_status='approved' WHERE id=1")
        self.assertEqual(self.client.put('/api/highlights/1',json={'description':'不能越权','expected_revision':self.revision(),'user_id':1}).status_code,403)
        self.assertEqual(self.client.delete('/api/highlights/1',json={'expected_revision':self.revision(),'user_id':1}).status_code,403)

    def test_member_cannot_manage_other_highlights_even_with_obsolete_grants(self):
        self.create()
        self.user = {'id': 2, 'role': 'supervisor', 'username': 'inspector'}
        grants = dict.fromkeys(api.ISSUE_MANAGEMENT_KEYS, True)
        with patch('app.get_effective_permissions', return_value=dict(grants, view_all_inspection_issues=True)):
            row = self.client.get('/api/highlights').get_json()['items'][0]
            for key in ('can_edit', 'can_delete', 'can_audit', 'can_change_inspector'):
                self.assertFalse(row[key])
            data = {'expected_revision': self.revision()}
            self.assertEqual(self.client.put('/api/highlights/1', json=dict(data, description='修改')).status_code, 403)
            self.assertEqual(self.client.delete('/api/highlights/1', json=data).status_code, 403)
            self.assertEqual(self.client.post('/api/highlights/1/audit',
                             json={'action': 'approve', 'expected_status': 'pending'}).status_code, 403)

    def test_only_change_inspector_cannot_change_description(self):
        self.create()
        self.user={'id':2,'role':'supervisor_manager','username':'inspector'}
        with patch('app.get_effective_permissions',return_value={'view_all_inspection_issues':True,'change_issue_inspector':True}):
            response=self.client.put('/api/highlights/1',json={'description':'越权修改','expected_revision':self.revision()})
            self.assertEqual(response.status_code,403)
            response=self.client.put('/api/highlights/1',json={'target_inspector_id':2,'expected_revision':self.revision()})
            self.assertEqual(response.status_code,200,response.json)

    def test_independent_ids_and_audit_cycle(self):
        self.assertEqual(self.create().get_json()['id'],'HL1')
        self.cur.execute('SELECT inspector_id,audit_status FROM inspection_highlights WHERE id=1')
        row=self.cur.fetchone();self.assertEqual(row['inspector_id'],1);self.assertEqual(row['audit_status'],'pending')
        response=self.client.post('/api/highlights/1/audit',json={'action':'approve','expected_status':'pending','user_id':3})
        self.assertEqual(response.status_code,200)
        self.assertEqual(self.client.post('/api/highlights/1/audit',json={'action':'reject','expected_status':'pending'}).status_code,409)
        self.assertEqual(self.client.post('/api/highlights/1/audit',json={'action':'reset','expected_status':'approved'}).status_code,200)
        self.assertEqual(self.client.post('/api/highlights/1/audit',json={'action':'reject','expected_status':'pending'}).status_code,200)
        self.cur.execute('SELECT actor_id FROM inspection_highlight_audits')
        self.assertEqual([r['actor_id'] for r in self.cur.fetchall()],[1,1,1])
        self.cur.execute("SELECT count(*) AS n FROM information_schema.columns WHERE table_name='inspection_highlights' AND column_name IN ('inspection_id','standard_id','rectification_result')")
        self.assertEqual(self.cur.fetchone()['n'],0)

    def test_multi_selection_queries_and_option_data(self):
        self.create(1,1); self.create(2,2)
        response = self.client.get('/api/highlights', query_string={'region':'["浦东","松金"]','table':'["现场","视频"]','inspectors':'["管理员","不存在"]'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.get_json()['total'],2)
        response = self.client.get('/api/highlights', query_string={'station':'["甲站"]','table':'["视频"]'})
        self.assertEqual(response.get_json()['total'],0)
        response = self.client.get('/api/highlights', query_string={'inspectors':'["管理"]'})
        self.assertEqual(response.get_json()['total'],0)
        options = self.client.get('/api/highlights/filter-options').get_json()
        self.assertEqual(options['inspectors'],['管理员'])
        self.assertEqual(options['managers'],['乙站长','站长'])

    def test_pagination_filters_and_station_scope(self):
        for _ in range(7): self.assertEqual(self.create().status_code,200)
        self.create(2)
        data=self.client.get('/api/highlights?page=2&page_size=5').get_json()
        self.assertEqual(data['total'],8);self.assertEqual(len(data['items']),3)
        self.assertEqual(self.client.get('/api/highlights?id=HL1').get_json()['total'],1)
        self.client.post('/api/highlights/1/audit',json={'action':'approve','expected_status':'pending'})
        self.client.post('/api/highlights/8/audit',json={'action':'approve','expected_status':'pending'})
        self.user={'id':3,'role':'station_manager','station_id':1}
        data=self.client.get('/api/highlights').get_json()
        self.assertEqual(data['total'],1); self.assertEqual(data['items'][0]['display_id'],'HL1')
        self.assertEqual(self.client.post('/api/highlights/8/audit',json={'action':'reject','expected_status':'approved'}).status_code,403)
        self.assertEqual(self.create().status_code,403)
        self.assertEqual(self.client.get('/api/highlights/filter-options').get_json()['stations'],['甲站'])

    def test_region_and_department_table_scope_and_contact_privacy(self):
        self.create(1,1); self.create(1,2); self.create(2,1)
        for identifier in (1,2,3):
            self.client.post(f'/api/highlights/{identifier}/audit',json={'action':'approve','expected_status':'pending'})
        self.user={'id':2,'role':'area_account'}
        with patch('app.get_effective_permissions',return_value={'limit_issue_station_region_scope':True,
                'limit_issue_inspection_table_scope':True,'audit_inspection_issues':True,'hide_inspector_contact_info':True}), \
             patch('app.get_effective_inspection_table_scope_ids',return_value={1}), \
             patch('app.get_effective_station_region_scope_values',return_value={'浦东'}):
            data=self.client.get('/api/highlights').get_json()
            self.assertEqual(data['total'],1)
            self.assertEqual(data['items'][0]['display_id'],'HL1')
            self.assertEqual(data['items'][0]['inspector'],'')
            self.assertNotIn('inspector_id',data['items'][0])
            for identifier in (2,3):
                self.assertEqual(self.client.post(f'/api/highlights/{identifier}/audit',json={'action':'reset','expected_status':'approved'}).status_code,403)
            self.assertEqual(self.client.get('/api/highlights/filter-options').get_json()['tables'],['现场'])
            with patch('app.get_effective_inspection_table_scope_ids',return_value=set()):
                self.assertEqual(self.client.get('/api/highlights').get_json()['total'],0)
        with patch('app.get_effective_permissions',return_value={}):
            self.assertEqual(self.client.get('/api/highlights').status_code,403)


if __name__=='__main__': unittest.main()

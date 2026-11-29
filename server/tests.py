import io
import json
import os
import tempfile
import unittest
from http.cookies import SimpleCookie
from pathlib import Path

from server.app import AppState, make_handler
from server.auth import utc_now_iso


class FakeSocket:
    def __init__(self, raw_request: bytes):
        self._in = io.BytesIO(raw_request)
        self._out = io.BytesIO()

    def makefile(self, mode: str, *args, **kwargs):
        if 'r' in mode:
            return self._in
        return self._out

    def sendall(self, data: bytes) -> None:
        self._out.write(data)

    def close(self) -> None:
        pass


class InMemoryApiClient:
    def __init__(self, handler_cls):
        self.handler_cls = handler_cls
        self.cookies: dict[str, str] = {}

    def request(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> tuple[int, dict, dict[str, str]]:
        body_bytes = json.dumps(body).encode('utf-8') if body is not None else b''
        headers = [
            f'{method} {path} HTTP/1.1',
            'Host: 127.0.0.1',
        ]
        if body is not None:
            headers.append('Content-Type: application/json')
            headers.append(f'Content-Length: {len(body_bytes)}')
        if self.cookies:
            cookie_str = '; '.join(f'{k}={v}' for k, v in self.cookies.items())
            headers.append(f'Cookie: {cookie_str}')
        if extra_headers:
            for k, v in extra_headers.items():
                headers.append(f'{k}: {v}')
        raw_req = ('\r\n'.join(headers) + '\r\n\r\n').encode('utf-8') + body_bytes

        sock = FakeSocket(raw_req)
        self.handler_cls(sock, ('127.0.0.1', 0), None)
        raw_resp = sock._out.getvalue()

        head_bytes, _, resp_body = raw_resp.partition(b'\r\n\r\n')
        head_lines = head_bytes.decode('utf-8', errors='replace').split('\r\n')
        status_code = int(head_lines[0].split(' ', 2)[1])
        resp_headers: dict[str, str] = {}
        for line in head_lines[1:]:
            if ':' in line:
                k, v = line.split(':', 1)
                resp_headers[k.strip().lower()] = v.strip()
            if line.lower().startswith('set-cookie:'):
                sc = SimpleCookie()
                sc.load(line.split(':', 1)[1].strip())
                for name, morsel in sc.items():
                    if morsel['max-age'] == '0' or morsel.value == '':
                        self.cookies.pop(name, None)
                    else:
                        self.cookies[name] = morsel.value

        payload = json.loads(resp_body.decode('utf-8')) if resp_body else {}
        return status_code, payload, resp_headers


class ContentPlannerBackendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.tmp_dir.name) / 'test.db'
        self.state = AppState(db_path=db_path)
        self.handler_cls = make_handler(self.state)

    def tearDown(self) -> None:
        self.state.close()
        self.tmp_dir.cleanup()

    def test_full_workflow_isolation_and_persistence(self) -> None:
        admin = InMemoryApiClient(self.handler_cls)

        # 1. Needs setup initially; non-Aidana login cannot claim ADMIN role
        status, me, _ = admin.request('GET', '/api/auth/me')
        self.assertEqual(status, 200)
        self.assertTrue(me['needs_setup'])
        self.assertEqual(me['admin_login'], 'Aidana')

        status, _, _ = admin.request(
            'POST',
            '/api/auth/setup',
            {'login': 'hacker', 'display_name': 'Hacker', 'password': 'secret123'},
        )
        self.assertEqual(status, 403)

        # Unauthenticated requests blocked
        status, _, _ = admin.request('GET', '/api/projects')
        self.assertEqual(status, 401)

        # 2. Setup sole Aidana admin account
        status, setup_res, _ = admin.request(
            'POST',
            '/api/auth/setup',
            {'login': 'Aidana', 'display_name': 'Aidana', 'password': 'secret123'},
        )
        self.assertEqual(status, 201)
        self.assertEqual(setup_res['user']['role'], 'ADMIN')

        # 3. Default project is "Мой личный бренд"
        status, proj_list, _ = admin.request('GET', '/api/projects')
        self.assertEqual(status, 200)
        self.assertEqual(proj_list['projects'][0]['name'], 'Мой личный бренд')
        aidana_proj_id = proj_list['projects'][0]['id']

        # 4. Content plan has 10 initial empty rows per period & auto-saves across logout/login
        for period in ('week', 'month', 'year'):
            status, cp, _ = admin.request('GET', f'/api/content-plan?period={period}')
            self.assertEqual(status, 200)
            self.assertEqual(len(cp['rows']), 10)

        new_rows = [{'topic': f'Тақырып {i}', 'reference_url': f'https://ex.kz/{i}'} for i in range(11)]
        status, saved_cp, _ = admin.request('PUT', '/api/content-plan', {'period': 'week', 'rows': new_rows})
        self.assertEqual(status, 200)
        self.assertEqual(len(saved_cp['rows']), 11)

        # 5. Reels, Stories, Ideas, and Admin settings
        status, _, _ = admin.request('PUT', '/api/reels', {'title': 'Рилс 1', 'script': 'Хук + Мәтін + CTA'})
        self.assertEqual(status, 200)
        status, _, _ = admin.request('PUT', '/api/stories', {'content': 'Сторис жоспары'})
        self.assertEqual(status, 200)
        status, _, _ = admin.request(
            'PUT',
            '/api/ideas',
            {'rows': [{'title': 'Идея 1', 'reference_url': 'https://ref.kz/1'}]},
        )
        self.assertEqual(status, 200)
        status, settings, _ = admin.request('GET', '/api/settings')
        self.assertEqual(settings['whatsapp_phone'], '77079750160')

        # Simulate Aidana's connected Instagram account (@aidana_sarsenkyzy) in DB
        self.state.conn.execute(
            """
            INSERT INTO instagram_connections (user_id, ig_account_id, ig_username, access_token, connected_at, last_synced_at, cached_metrics_json)
            VALUES (?, '1784140001', 'aidana_sarsenkyzy', 'SECRET_META_TOKEN', ?, ?, ?)
            """,
            (
                setup_res['user']['id'],
                utc_now_iso(),
                utc_now_iso(),
                json.dumps({'followers': 12500, 'reach': 40000}),
            ),
        )
        self.state.conn.commit()
        status, aidana_ig, _ = admin.request('GET', '/api/instagram/status')
        self.assertTrue(aidana_ig['connected'])
        self.assertEqual(aidana_ig['ig_username'], 'aidana_sarsenkyzy')
        self.assertNotIn('access_token', aidana_ig)

        # 6. Public self-registration creates isolated normal users (never ADMIN)
        user_a = InMemoryApiClient(self.handler_cls)
        status, reg_a, _ = user_a.request(
            'POST',
            '/api/auth/register',
            {'login': 'aigerim', 'display_name': 'Айгерім', 'password': 'passA1', 'role': 'ADMIN'},
        )
        self.assertEqual(status, 201)
        self.assertEqual(reg_a['user']['role'], 'CLIENT')
        self.assertFalse(reg_a['user']['is_managed'])

        user_b = InMemoryApiClient(self.handler_cls)
        status, reg_b, _ = user_b.request(
            'POST',
            '/api/auth/register',
            {'login': 'dana', 'display_name': 'Дана', 'password': 'passB1'},
        )
        self.assertEqual(status, 201)
        self.assertEqual(reg_b['user']['role'], 'CLIENT')

        # User A's Instagram is completely disconnected and NEVER shows Aidana's token or stats
        status, ig_a, _ = user_a.request('GET', '/api/instagram/status')
        self.assertEqual(status, 200)
        self.assertFalse(ig_a['connected'])
        self.assertIsNone(ig_a['metrics'])
        self.assertIsNone(ig_a['ig_username'])

        # User A gets their own isolated project, ideas, user_settings, content plan
        status, a_projs, _ = user_a.request('GET', '/api/projects')
        self.assertEqual(len(a_projs['projects']), 1)
        a_proj_id = a_projs['projects'][0]['id']
        self.assertNotEqual(a_proj_id, aidana_proj_id)

        status, a_ideas, _ = user_a.request('GET', '/api/ideas')
        self.assertEqual(a_ideas['rows'], [])

        # User A creates own extra project and saves personal user_settings
        status, a_new_proj, _ = user_a.request('POST', '/api/projects', {'name': 'Менің дүкенім'})
        self.assertEqual(status, 201)
        status, _, _ = user_a.request(
            'PUT',
            '/api/settings',
            {'user_settings': {'theme_note': 'Aigerim private note'}},
        )
        self.assertEqual(status, 200)
        # User A cannot modify Admin's whatsapp_phone
        status, _, _ = user_a.request('PUT', '/api/settings', {'whatsapp_phone': '77000000000'})
        self.assertEqual(status, 403)

        # User B cannot see User A's settings, projects, or Aidana's projects (403)
        status, b_settings, _ = user_b.request('GET', '/api/settings')
        self.assertEqual(b_settings['user_settings'], {})
        status, _, _ = user_b.request('GET', f'/api/projects/{a_new_proj["id"]}')
        self.assertEqual(status, 403)
        status, _, _ = user_b.request('GET', f'/api/projects/{aidana_proj_id}')
        self.assertEqual(status, 403)

        # Admin does NOT see independent self-registered users' private projects
        status, admin_projs_after_reg, _ = admin.request('GET', '/api/projects')
        self.assertEqual(len(admin_projs_after_reg['projects']), 1)
        status, _, _ = admin.request('GET', f'/api/projects/{a_new_proj["id"]}')
        self.assertEqual(status, 403)

        # 7. Admin creates managed clients and controls permissions
        status, _, _ = admin.request(
            'POST',
            '/api/admin/clients',
            {
                'login': 'makpal',
                'display_name': 'Мақпал',
                'password': 'pass1',
                'project_name': 'Мақпал',
            },
        )
        self.assertEqual(status, 201)
        status, _, _ = admin.request(
            'POST',
            '/api/admin/clients',
            {
                'login': 'client2',
                'display_name': 'Клиент 2',
                'password': 'pass2',
                'project_name': 'Клиент 2',
            },
        )
        self.assertEqual(status, 201)

        status, all_projects, _ = admin.request('GET', '/api/projects')
        self.assertEqual(len(all_projects['projects']), 3)
        makpal_proj = next(p for p in all_projects['projects'] if p['name'] == 'Мақпал')
        client2_proj = next(p for p in all_projects['projects'] if p['name'] == 'Клиент 2')

        # 8. Managed client logs in and accesses only their own project
        c1 = InMemoryApiClient(self.handler_cls)
        status, c1_login, _ = c1.request('POST', '/api/auth/login', {'login': 'makpal', 'password': 'pass1'})
        self.assertEqual(status, 200)
        self.assertTrue(c1_login['user']['is_managed'])

        status, _, _ = c1.request('GET', f'/api/projects/{client2_proj["id"]}')
        self.assertEqual(status, 403)
        status, _, _ = c1.request('POST', '/api/projects', {'name': 'Hack'})
        self.assertEqual(status, 403)
        status, _, _ = c1.request('GET', '/api/admin/clients')
        self.assertEqual(status, 403)

        # Managed client edits plan, script, and leaves comment
        status, _, _ = c1.request(
            'PUT',
            f'/api/projects/{makpal_proj["id"]}/plan',
            {'rows': [{'topic': 'Жаңа рилс тақырыбы', 'reference_url': 'https://ig.me/1'}]},
        )
        self.assertEqual(status, 200)
        status, _, _ = c1.request(
            'PUT',
            f'/api/projects/{makpal_proj["id"]}/script',
            {'script_title': 'Менің тақырыбым', 'script_body': 'Сценарий мәтіні'},
        )
        self.assertEqual(status, 200)
        status, proj_detail, _ = c1.request(
            'POST',
            f'/api/projects/{makpal_proj["id"]}/comments',
            {'body': 'Өте жақсы идея!'},
        )
        self.assertEqual(status, 201)
        self.assertEqual(len(proj_detail['comments']), 1)

        # 9. Admin disables managed client's script edit permission -> enforced with 403
        status, clients_res, _ = admin.request('GET', '/api/admin/clients')
        makpal_user = next(c for c in clients_res['clients'] if c['login'] == 'makpal')
        status, _, _ = admin.request(
            'PATCH',
            f'/api/admin/clients/{makpal_user["id"]}',
            {'permissions': {'can_edit_scripts': False}},
        )
        self.assertEqual(status, 200)

        status, _, _ = c1.request(
            'PUT',
            f'/api/projects/{makpal_proj["id"]}/script',
            {'script_title': 'Blocked', 'script_body': 'Blocked'},
        )
        self.assertEqual(status, 403)

        # 10. Logout & re-login preserves admin data
        status, _, _ = admin.request('POST', '/api/auth/logout', {})
        self.assertEqual(status, 200)
        admin2 = InMemoryApiClient(self.handler_cls)
        status, _, _ = admin2.request('POST', '/api/auth/login', {'login': 'Aidana', 'password': 'secret123'})
        self.assertEqual(status, 200)
        status, cp_after, _ = admin2.request('GET', '/api/content-plan?period=week')
        self.assertEqual(len(cp_after['rows']), 11)
        status, reels_after, _ = admin2.request('GET', '/api/reels')
        self.assertEqual(reels_after['title'], 'Рилс 1')

    def test_env_admin_bootstrap_and_cors_headers(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        old_pw = os.environ.get('ADMIN_PASSWORD')
        old_origins = os.environ.get('ALLOWED_ORIGINS')
        try:
            os.environ['ADMIN_PASSWORD'] = 'aidanaStrongPass'
            os.environ['ALLOWED_ORIGINS'] = 'https://planner.example.com'
            state = AppState(db_path=Path(tmp.name) / 'env.db')
            client = InMemoryApiClient(make_handler(state))

            status, me, headers = client.request(
                'GET',
                '/api/auth/me',
                extra_headers={'Origin': 'https://planner.example.com'},
            )
            self.assertEqual(status, 200)
            self.assertFalse(me['needs_setup'])
            self.assertEqual(headers.get('access-control-allow-origin'), 'https://planner.example.com')
            self.assertEqual(headers.get('access-control-allow-credentials'), 'true')

            status, login_res, resp_headers = client.request(
                'POST',
                '/api/auth/login',
                {'login': 'Aidana', 'password': 'aidanaStrongPass'},
                extra_headers={'X-Forwarded-Proto': 'https'},
            )
            self.assertEqual(status, 200)
            self.assertEqual(login_res['user']['role'], 'ADMIN')
            self.assertIn('Secure', resp_headers.get('set-cookie', ''))
            state.close()
        finally:
            if old_pw is None:
                os.environ.pop('ADMIN_PASSWORD', None)
            else:
                os.environ['ADMIN_PASSWORD'] = old_pw
            if old_origins is None:
                os.environ.pop('ALLOWED_ORIGINS', None)
            else:
                os.environ['ALLOWED_ORIGINS'] = old_origins
            tmp.cleanup()


if __name__ == '__main__':
    unittest.main()

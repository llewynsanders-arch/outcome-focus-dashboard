"""Run directly on a local Docker host. No external accounts or endpoints."""
import json
import os
from pathlib import Path
import secrets
import subprocess
import time
import unittest
from contextlib import ExitStack
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError, URLError

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
URL = 'http://localhost/index-v133.html'
HTTP = build_opener(ProxyHandler({}))


def docker(*args, env=None, sql=None):
    return subprocess.run(['docker', *args], input=sql, text=True, check=True,
                          stdout=subprocess.PIPE, env=env).stdout.strip()


def start(stack):
    name = 'planner-' + secrets.token_hex(6)
    jwt, password = secrets.token_hex(32), secrets.token_hex(20)
    docker('network', 'create', name)
    stack.callback(docker, 'network', 'rm', name)

    def launch(tag, image, port=None, **env):
        container = name + tag
        publish = ['-p', f'127.0.0.1::{port}'] if port else []
        flags = [item for key in env for item in ('-e', key)]
        docker('run', '-d', '--name', container, '--network', name, *publish,
               *flags, image, env={**os.environ, **env})
        stack.callback(docker, 'rm', '-fv', container)
        if port:
            return 'http://' + docker('port', container, str(port))

    db = name + 'db'
    launch('db', 'postgres:16-alpine', POSTGRES_PASSWORD=password)
    for _ in range(60):
        if subprocess.run(['docker','exec',db,'pg_isready','-h','127.0.0.1','-U','postgres'],
                          stdout=subprocess.DEVNULL).returncode == 0:
            break
        time.sleep(.5)
    docker('exec','-i',db,'psql','-v','ON_ERROR_STOP=1','-U','postgres',
           sql=(HERE/'schema.sql').read_text()+f"alter role api password '{password}';")
    auth = launch('auth','supabase/gotrue:v2.177.0',9999,
                  GOTRUE_DB_DRIVER='postgres', GOTRUE_DB_DATABASE_URL=f'postgres://postgres:{password}@{db}:5432/postgres?sslmode=disable&search_path=auth',
                  GOTRUE_API_HOST='0.0.0.0', GOTRUE_API_PORT='9999', API_EXTERNAL_URL='http://localhost:9999',
                  GOTRUE_SITE_URL='http://localhost', GOTRUE_JWT_SECRET=jwt,
                  GOTRUE_JWT_AUD='authenticated', GOTRUE_JWT_DEFAULT_GROUP_NAME='authenticated',
                  GOTRUE_EXTERNAL_EMAIL_ENABLED='true', GOTRUE_MAILER_AUTOCONFIRM='true')
    rest = launch('rest','postgrest/postgrest:v12.2.12',3000,
                  PGRST_DB_URI=f'postgres://api:{password}@{db}:5432/postgres',
                  PGRST_DB_ANON_ROLE='anon', PGRST_JWT_SECRET=jwt)
    for endpoint in [auth+'/health', rest+'/']:
        for _ in range(40):
            try:
                HTTP.open(endpoint, timeout=2).close()
                break
            except (URLError, OSError):
                time.sleep(.3)
        else:
            raise RuntimeError('Local service unavailable: '+endpoint)
    return auth, rest


class Cloud(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = ExitStack()
        cls.addClassCleanup(stack.close)
        cls.auth, cls.rest = start(stack)
        engine = stack.enter_context(sync_playwright())
        cls.browser = engine.chromium.launch(executable_path=os.getenv('CHROMIUM_PATH'))
        stack.callback(cls.browser.close)
        cls.accounts = {}
        for label in ['alice', 'bob']:
            page = cls.device()
            cls.accounts[label] = (label+'@example.com', secrets.token_urlsafe(24))
            cls.sign(page, label, 'SignUp')
            if page.locator('.otitle').count() or page.locator('.lms131-row').count():
                raise AssertionError('New planner was not empty')
            page.context.close()

    @classmethod
    def device(cls, mobile=False):
        context = cls.browser.new_context(service_workers='block', is_mobile=mobile,
            has_touch=mobile, viewport={'width':390,'height':844} if mobile else {'width':1280,'height':900})
        def intercept(route):
            req = route.request
            if req.url == URL:
                return route.fulfill(path=HERE.parents[1]/'index-v133.html')
            # Only the local containers can receive requests. Never forward the public API key.
            base = 'https://agrhkfxrfqcxnkgupthj.supabase.co'
            for prefix, dest in [('/auth/v1/', cls.auth), ('/rest/v1/', cls.rest)]:
                if req.url.startswith(base+prefix):
                    headers = {k:v for k,v in req.headers.items() if k in ['authorization','prefer','content-type']}
                    request = Request(dest+'/'+req.url[len(base+prefix):], req.post_data_buffer,
                                      headers, method=req.method)
                    try:
                        response = HTTP.open(request,timeout=5)
                    except HTTPError as error:
                        response = error
                    return route.fulfill(status=response.status,body=response.read(),
                                         content_type='application/json',headers={'Access-Control-Allow-Origin':'*'})
            route.abort()
        context.route('**/*',intercept)
        page = context.new_page()
        page.on('dialog', lambda dialog: dialog.accept())
        page.set_default_timeout(6500)
        page.goto(URL)
        return page

    @classmethod
    def sign(cls, page, label, button='SignIn'):
        email,password = cls.accounts[label]
        page.fill('#cloud129Email',email)
        page.fill('#cloud129Password',password)
        with page.expect_navigation():
            page.click('#cloud129'+button)
        page.wait_for_function("email=>cloud129Who.textContent===email && !cloud129Upload.disabled",arg=email)

    def login(self, label, mobile=False):
        page = self.device(mobile)
        self.addCleanup(page.context.close)
        self.sign(page,label)
        return page

    def add(self,page,title):
        page.click('#lifeNav')
        page.click('#addLifeOutcomeButton')
        page.locator('.otitle').last.fill(title)
        page.locator('.lms131-add').last.click()
        page.locator('.lms131-main input[type=text]').last.fill(title)
        page.locator('.lms131-actions button:first-child').last.click()
        page.locator('.lms131-actions button:last-child').last.click()
        page.click('#homeNav')

    def upload(self,page):
        page.evaluate("cloud129Status.textContent=''")
        page.click('#cloud129Upload')
        page.wait_for_function("()=>cloud129Status.textContent.includes('backup saved')")

    def logout(self,page):
        page.click('#cloud129SignOut')
        with page.expect_navigation():
            page.click('#logoutConfirm')
        page.wait_for_selector('#cloud129SignIn')

    def state(self,page,done):
        for view, box in [('life','.lms131-main input[type=checkbox]'),('week','.week-action-check'),
                          ('today','.action-card:has(.action-text[value="Sync step"]) .action-checkbox')]:
            page.click('#'+view+'Nav')
            self.assertEqual(page.locator(box).last.is_checked(),done,view)

    def restore(self, page):
        with page.expect_navigation():
            page.click('#cloud129Download')

    def test_restored_outcome_removed_on_logout(self):
        source = self.login('alice')
        self.add(source, 'Private restored goal')
        self.upload(source)
        page = self.login('alice', True)
        page.click('#cloud129Upload')
        page.wait_for_function("()=>cloud129Status.textContent.includes('Cloud backup protected')")
        self.restore(page)
        self.assertIn('Private restored goal', page.inner_text('#homeOutcomes'))
        page.click('#cloud129Auto')
        page.wait_for_function("()=>cloud129Auto.textContent.includes('Pause')")
        self.logout(page)
        page.reload()
        self.assertNotIn('Private restored goal', page.inner_text('body'))
        self.assertFalse(page.evaluate("""() => Object.keys(localStorage).some(
            key => key.startsWith('lms133:user:') || key === 'lms133SupabaseSession'
                || localStorage.getItem(key).includes('Private restored goal'))"""))
        self.sign(page, 'bob')
        self.assertNotIn('Private restored goal', page.inner_text('body'))
        self.assertEqual(page.locator('.otitle').count(), 0)
        self.logout(page)
        self.sign(page, 'alice')
        self.assertEqual(page.locator('.otitle').count(), 0)
        self.restore(page)
        self.assertIn('Private restored goal', page.inner_text('#homeOutcomes'))

    def test_unsaved_review_and_backup(self):
        page = self.login('bob')
        self.add(page, 'Cloud original')
        self.upload(page)
        self.add(page, 'Local change')
        page.click('#cloud129SignOut')
        self.assertIn('unsaved', page.inner_text('#logoutWarning'))
        page.click('#logoutCancel')
        self.assertEqual(page.locator('.otitle').last.input_value(), 'Local change')
        page.click('#cloud129SignOut')
        with page.expect_download() as download:
            page.click('#logoutBackup')
        file = json.loads(download.value.path().read_bytes())
        self.assertIn('Local change', file['data']['lifeManagementOutcomesV19'])
        self.assertNotIn('access_token', json.dumps(file))
        self.logout(page)
        self.sign(page, 'bob')
        self.restore(page)
        self.assertEqual(page.locator('.otitle').count(), 1)
        self.assertEqual(page.locator('.otitle').first.input_value(), 'Cloud original')

    def test_other_tab_edit_requires_new_review(self):
        page = self.login('alice')
        self.add(page, 'First')
        second = page.context.new_page()
        second.set_default_timeout(6500)
        second.goto(URL)
        page.click('#cloud129SignOut')
        self.add(second, 'Later')
        page.click('#logoutConfirm')
        self.assertIn('changed during review', page.inner_text('#logoutWarning'))
        page.click('#logoutCancel')
        page.reload()
        self.assertEqual(page.locator('.otitle').last.input_value(), 'Later')

    def test_scoped_cleanup(self):
        page = self.login('bob')
        self.add(page,'Local only')
        page.evaluate("""() => {
            localStorage.setItem('unrelated','preserve');
            localStorage.setItem('lifeManagementOutcomesV19','[]');
            localStorage.setItem('lms133:user:another:current','preserve');
            const id=JSON.parse(localStorage.getItem('lms133SupabaseSession')).user.id;
            localStorage.setItem('lms133:user:'+id+':orphan:history','Local only');
        }""")
        self.logout(page)
        self.assertTrue(page.evaluate("""() =>
            !JSON.stringify(localStorage).includes('Local only') &&
            localStorage.getItem('unrelated')==='preserve' &&
            localStorage.getItem('lifeManagementOutcomesV19')==='[]' &&
            localStorage.getItem('lms133:user:another:current')==='preserve'
        """))

    def test_account_switch(self):
        page = self.login('bob')
        self.assertEqual(page.locator('.otitle').count(),0)
        self.add(page,'Private B')
        self.upload(page)
        self.logout(page)
        self.assertEqual(page.locator('.otitle').count(),0)
        self.sign(page,'alice')
        self.assertEqual(page.locator('.otitle').count(),0)
        self.logout(page)
        self.sign(page,'bob')
        self.assertEqual(page.locator('.otitle').count(),0)
        self.restore(page)
        self.assertEqual(page.locator('.otitle').last.input_value(),'Private B')

    def test_guest_and_legacy_data(self):
        page = self.device()
        self.addCleanup(page.context.close)
        page.evaluate("""() => localStorage.setItem('lifeManagementOutcomesV19',
                       JSON.stringify([{title:'Unassigned'}]))""")
        page.reload()
        self.add(page,'Guest')
        self.sign(page,'alice')
        self.assertEqual(page.locator('.otitle').count(),0)
        self.assertEqual(page.locator('.lms131-row').count(),0)
        self.assertFalse(page.evaluate("JSON.stringify([dayData,weekData]).includes('Guest')"))
        self.logout(page)
        self.assertEqual(page.locator('.otitle').last.input_value(),'Guest')
        self.assertEqual(page.evaluate("JSON.parse(localStorage.getItem('lifeManagementOutcomesV19'))[0].title"),
                         'Unassigned')

    def test_logout_in_other_tab(self):
        a = self.login('alice')
        self.add(a,'Tab private')
        b = a.context.new_page()
        b.set_default_timeout(6000)
        b.goto(URL)
        self.assertEqual(b.locator('.otitle').last.input_value(),'Tab private')
        self.logout(a)
        b.wait_for_selector('#cloud129SignIn')
        self.assertEqual(b.locator('.otitle').count(),0)
        self.assertTrue(b.evaluate("localStorage.getItem('lms133SupabaseSession')===null"))

    def test_token_refresh(self):
        page = self.login('bob')
        self.add(page,'Refresh')
        page.evaluate("""() => {
            const key='lms133SupabaseSession', session=JSON.parse(localStorage.getItem(key));
            session.expires_at=1;
            localStorage.setItem(key, JSON.stringify(session));
        }""")
        page.reload()
        page.wait_for_function("()=>cloud129Status.textContent.startsWith('Signed in.')")
        self.assertTrue(page.evaluate("JSON.parse(localStorage.getItem('lms133SupabaseSession')).expires_at>1"))
        self.assertEqual(page.locator('.otitle').last.input_value(),'Refresh')

    def backup(self, page):
        with page.expect_download() as event:
            page.click('#b127Backup')
        return json.loads(event.value.path().read_bytes())

    def select_backup(self, page, backup):
        page.set_input_files('#b127File', {
            'name':'synthetic.json', 'mimeType':'application/json',
            'buffer':json.dumps(backup).encode()
        })
        page.wait_for_function("()=>b127Status.textContent.includes('ready') || b127Status.textContent.includes('Cannot restore')")

    def test_legacy_migration(self):
        page = self.device()
        self.addCleanup(page.context.close)
        legacy = 'http://localhost/index-v132.html'
        page.route(legacy, lambda route: route.fulfill(path=HERE.parents[1]/'index-v132.html'))
        page.goto(legacy)
        page.evaluate("""() => {
            localStorage.setItem('lifeManagementHabitsV120',JSON.stringify([
                {id:'sample',name:'Habit',days:[1],checks:{'2025-01-06':true}}]));
            localStorage.setItem('lifeManagementDailyHistoryV19',JSON.stringify({
                '2025-01-06':{actions:[{text:'Past',completed:true}]}}));
        }""")
        page.reload()
        self.add(page,'Sync step')
        page.click('#lifeNav')
        page.click('.lms131-main input[type=checkbox]')
        page.reload()
        old = self.backup(page)
        page.goto(URL)
        self.select_backup(page,old)
        self.assertTrue(page.is_disabled('#b127Restore'))
        self.sign(page,'alice')
        self.assertEqual(page.locator('.otitle').count(),0)
        self.add(page,'Safety copy')
        self.upload(page)
        page.click('#cloud129Auto')
        page.wait_for_function("()=>cloud129Auto.textContent.includes('Pause')")
        self.select_backup(page,old)
        with page.expect_navigation():
            page.click('#b127Restore')
        self.assertEqual(page.inner_text('#cloud129Auto'),'Enable Automatic Sync')
        self.assertEqual(self.backup(page)['data'], old['data'])
        self.state(page,True)
        page.click('#homeNav')
        self.logout(page)
        self.sign(page,'bob')
        self.assertEqual(page.locator('.otitle').count(),0)
        page.goto(legacy)
        self.assertEqual(self.backup(page)['data'], old['data'])

    def test_wrong_owner_and_invalid_backup(self):
        page = self.login('alice')
        self.add(page,'Alice only')
        backup = self.backup(page)
        self.logout(page)
        self.sign(page,'bob')
        self.add(page,'Bob only')
        before = self.backup(page)
        for invalid in [backup,dict(before,data={'lifeManagementOutcomesV19':'{}'}),
                        dict(before,data={'lms133SupabaseSession':'{}'})]:
            self.select_backup(page,invalid)
            self.assertTrue(page.is_disabled('#b127Restore'))
        self.assertEqual(self.backup(page)['data'],before['data'])

    def test_restore_storage_full(self):
        page = self.login('bob')
        self.add(page,'First')
        original = self.backup(page)
        self.add(page,'Second')
        # Compare two reloaded snapshots after the planner normalizes blank actions.
        page.reload()
        before = self.backup(page)
        self.select_backup(page,original)
        page.evaluate("""()=>{
            const save=Storage.prototype.setItem;
            Storage.prototype.setItem=function(key,value){
                if(key.endsWith(':current'))throw new DOMException('Full','QuotaExceededError');
                return save.call(this,key,value);
            };
        }""")
        page.click('#b127Restore')
        page.wait_for_function("()=>b127Status.textContent.includes('Restore stopped')")
        self.assertEqual(self.backup(page)['data'],before['data'])
        page.reload()
        self.assertEqual(page.locator('.otitle').count(),2)
        self.assertEqual(self.backup(page)['data'],before['data'])

    def test_conflict_keeps_both_versions(self):
        a = self.login('alice')
        self.add(a,'Original')
        self.upload(a)
        b = self.login('alice',True)
        with b.expect_navigation():
            b.click('#cloud129Download')
        b.click('#cloud129Auto')
        b.wait_for_function("()=>cloud129Auto.textContent.includes('Pause')")
        self.add(b,'Mobile edit')
        self.add(a,'Desktop edit')
        self.upload(a)
        b.evaluate("window.dispatchEvent(new Event('online'))")
        b.wait_for_function("()=>cloud129AutoInfo.textContent.includes('both this device')")
        self.assertEqual(b.locator('.otitle').last.input_value(),'Mobile edit')
        fresh = self.login('alice')
        with fresh.expect_navigation():
            fresh.click('#cloud129Download')
        self.assertEqual(fresh.locator('.otitle').last.input_value(),'Desktop edit')

    def test_offline_logout(self):
        page = self.login('bob')
        self.add(page,'Local only')
        page.route('**/auth/v1/logout*', lambda route: route.abort())
        self.logout(page)
        page.reload()
        self.assertEqual(page.locator('.otitle').count(),0)
        self.assertTrue(page.evaluate("localStorage.getItem('lms133SupabaseSession')===null"))

    def test_sync(self):
        a = self.login('alice')
        self.add(a,'Sync step')
        self.upload(a)
        b = self.login('alice',True)
        with b.expect_navigation():
            b.click('#cloud129Download')
        self.state(b,False)
        b.click('#homeNav')
        for p in [a,b]:
            p.click('#cloud129Auto')
            p.wait_for_function("()=>cloud129Auto.textContent.includes('Pause')")
        for sender,receiver,done,nav,box in [
            (a,b,True,'week','.week-action-check'),
            (b,a,False,'today','.action-card:has(.action-text[value="Sync step"]) .action-checkbox')]:
            sender.click('#'+nav+'Nav')
            sender.locator(box).last.click()
            sender.evaluate("window.dispatchEvent(new Event('online'))")
            sender.wait_for_function("()=>cloud129AutoInfo.textContent.includes('Saved changes')")
            with receiver.expect_navigation():
                receiver.evaluate("window.dispatchEvent(new Event('online'))")
            self.state(receiver,done)
            receiver.reload()
            self.state(receiver,done)
        a.click('#homeNav')
        self.logout(a)
        self.sign(a,'alice')
        self.restore(a)
        self.state(a,False)

    def test_local_policies(self):
        # Exercise only the ephemeral database created for this test suite.
        ids = []
        for label in self.accounts:
            page = self.login(label)
            self.add(page,label)
            self.upload(page)
            token = page.evaluate("JSON.parse(localStorage.getItem('lms133SupabaseSession')).access_token")
            url = self.rest+'/life_management_data'
            rows = json.load(HTTP.open(Request(url,headers={'Authorization':'Bearer '+token})))
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['user_id'],page.evaluate("JSON.parse(localStorage.getItem('lms133SupabaseSession')).user.id"))
            ids.append(rows[0]['user_id'])
        self.assertNotEqual(ids[0],ids[1])
        # Validate the disposable policy with the two fixture owners only.
        headers = {'Authorization':'Bearer '+token,'Content-Type':'application/json',
                   'Prefer':'return=representation'}
        other = url+'?user_id=eq.'+ids[0]
        self.assertEqual(json.load(HTTP.open(Request(other,headers=headers))),[])
        update = Request(other,b'{"revision":99}',headers,method='PATCH')
        self.assertEqual(json.load(HTTP.open(update)),[])
        with self.assertRaises(HTTPError) as denied:
            HTTP.open(url)
        self.assertIn(denied.exception.code,[401,403])


if __name__ == '__main__':
    unittest.main(verbosity=2)

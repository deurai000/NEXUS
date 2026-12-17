import json
import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from controllers import auth, routines


class RoutineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(auth, "DB_PATH", Path(tmp.name)/"test.db"))
        self.enterContext(patch.dict(os.environ, NEXUS_ROUTINES="1"))
        auth.initialize_database()
        routines.initialize()
        self.owner = auth.validate_device(auth.authorize_device("Phone"))
        self.viewer = self.owner
        app = Flask(__name__)
        app.register_blueprint(routines.routes(lambda:self.viewer,lambda:None))
        self.client = app.test_client()
        self.job = dict(action="save",clock="09:00",days="01234",
                        workspace=json.dumps(dict(name="Test",apps=["notepad"])))
        self.monday = datetime(2026,12,14,9,0)
        self.worker = self.enterContext(patch.object(routines.threading,"Thread"))

    def post(self, **values):
        return self.client.post("/api/routines",data={**self.job,**values})

    def read(self):
        return self.client.get("/api/routines").json

    def test_invalid_settings(self):
        for fields in [dict(days=""),dict(clock="24:00"),dict(days="99"),
                       dict(workspace='{"name":"Bad","apps":["unknown"]}')]:
            self.assertEqual(self.post(**fields).status_code,400)
        self.assertEqual(self.read()["jobs"],[])

    def test_opt_in(self):
        os.environ["NEXUS_ROUTINES"]="0"
        self.assertEqual(self.post().status_code,403)
        self.assertEqual(self.post(action="share").status_code,200)
        self.viewer=None
        self.assertEqual(self.post().status_code,401)

    def test_only_once(self):
        self.post()
        routines.tick(datetime(2026,12,13,9,0))
        self.worker.assert_not_called()
        routines.tick(self.monday)
        routines.tick(self.monday)
        self.worker.assert_called_once()
        with patch.object(routines.applications,"launch_application",return_value={"success":True}) as launch:
            routines.run_job(*self.worker.call_args.kwargs["args"])
            launch.assert_called_once_with("notepad")
        self.assertEqual(self.read()["history"][0]["result"],"Completed")

    def test_owner_and_revocation(self):
        self.post()
        self.post(action="share")
        self.viewer=auth.validate_device(auth.authorize_device("Tablet"))
        self.assertEqual(len(self.read()["library"]),1)
        self.assertEqual(self.post(action="pause",id=1).status_code,404)
        self.assertEqual(self.post(action="unshare",id=1).status_code,404)
        auth.revoke_device(self.owner["id"])
        self.assertEqual(self.read()["library"],[])
        self.assertEqual(self.read()["jobs"],[])
        routines.tick(self.monday)
        self.worker.assert_not_called()

    def test_pause(self):
        self.post()
        self.post(action="pause",id=1)
        routines.tick(self.monday)
        self.worker.assert_not_called()
        self.post(action="resume",id=1)
        routines.tick(self.monday)
        self.worker.assert_called_once()
        self.post(action="delete",id=1)
        self.assertFalse(routines.valid_run(self.worker.call_args.kwargs["args"][0]))

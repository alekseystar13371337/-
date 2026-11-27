"""PostgreSQL integration test and optional HTTP timing protocol. No production data required."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from http.client import HTTPConnection
import json
import math
import os
from pathlib import Path
from statistics import median
from threading import Barrier, Lock
from time import perf_counter
from unittest import skipUnless
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.db import connection
from django.test import LiveServerTestCase, override_settings
from django.utils import timezone

from .http import lock_club
from .models import Booking, Training
from .test_release_review import prepare_club, athlete, add_member, signed_in


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL")
@override_settings(STATIC_URL="/static/", MEDIA_URL="/media/", ALLOWED_HOSTS=["localhost", "127.0.0.1"])
class BookingWireTests(LiveServerTestCase):
    host = '127.0.0.1'

    def training(self, group):
        return Training.objects.create(club=group.club, group=group, room="A", duration=50,
                                       starts_at=timezone.now()+timedelta(hours=2))

    def customer(self, group, username):
        child = athlete(group, username)
        member = add_member(username, group.club, "client", athlete=child)
        session = signed_in(member).cookies[settings.SESSION_COOKIE_NAME].value
        return f"{settings.SESSION_COOKIE_NAME}={session}; csrftoken={'a'*32}"

    def post(self, spec):
        cookie, pk = spec
        url = urlsplit(self.live_server_url)
        conn = HTTPConnection(url.hostname, url.port, timeout=15)
        try:
            start = perf_counter()
            conn.request("POST", f"/api/bookings/{pk}", body=b"{}",
                         headers={"Cookie":cookie,"Content-Type":"application/json","X-CSRFToken":"a"*32})
            res = conn.getresponse()
            res.read()
            return res.status, (perf_counter()-start)*1000
        finally:
            conn.close()

    def test_parallel_last_slot_and_repeated_post(self):
        _, _, group = prepare_club("HTTP race", capacity=1)
        cookies = [self.customer(group,f"racer{i}") for i in range(2)]
        records = []
        rounds = 12 if os.getenv("BOOKING_PROTOCOL_DIR") else 1
        with ThreadPoolExecutor(2) as pool:
            for mode in ("different", "same"):
                for run in range(rounds):
                    slot = self.training(group)
                    gate = Barrier(2, timeout=12)
                    pids = []
                    def synced(club):
                        with connection.cursor() as cur:
                            cur.execute("SELECT pg_backend_pid()")
                            pids.append(cur.fetchone()[0])
                        gate.wait()
                        return lock_club(club)
                    specs = [(cookies[0],slot.pk),(cookies[int(mode=="different")],slot.pk)]
                    with patch("club.bookings.lock_club", side_effect=synced):
                        outcomes = sorted(status for status, _ in pool.map(self.post,specs))
                    rows = Booking.objects.filter(training=slot).count()
                    self.assertEqual(len(set(pids)),2)
                    self.assertEqual(outcomes, [201,409] if mode=="different" else [200,201])
                    self.assertEqual(rows,1)
                    records.append(dict(mode=mode,trial=run+1,pids=pids,status=outcomes,rows=rows))
        self.write("race",records)

    def write(self,key,data):
        target = os.getenv("BOOKING_PROTOCOL_DIR")
        if target:
            (Path(target)/(key+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2), encoding="utf-8")

    @skipUnless(os.getenv("BOOKING_PROTOCOL_DIR"), "Optional timing run")
    def test_lock_scope_cost(self):
        count = 4
        _,_,common = prepare_club("shared",capacity=1)
        groups = {"shared":[common]*count,"separate":[prepare_club(f"club{i}",capacity=1)[2] for i in range(count)]}
        clients = {k:[self.customer(g,f"{k}-{i}") for i,g in enumerate(gs)] for k,gs in groups.items()}
        data = {k:{"http_ms":[],"lock_ms":[]} for k in groups}
        mutex = Lock()
        with ThreadPoolExecutor(count) as pool:
            for trial in range(22):
                for mode in (("shared","separate") if trial%2==0 else ("separate","shared")):
                    specs = [(cookie,self.training(group).pk) for cookie, group in zip(clients[mode],groups[mode])]
                    gate=Barrier(count,timeout=15)
                    observed=[]
                    def measure(club):
                        gate.wait()
                        start=perf_counter()
                        result=lock_club(club)
                        with mutex:
                            observed.append((perf_counter()-start)*1000)
                        return result
                    with patch("club.bookings.lock_club",side_effect=measure):
                        replies=list(pool.map(self.post,specs))
                    self.assertEqual([r[0] for r in replies],[201]*count)
                    self.assertEqual(Booking.objects.filter(training_id__in=[s[1] for s in specs]).count(),count)
                    if trial>=2:
                        data[mode]["http_ms"].extend(r[1] for r in replies)
                        data[mode]["lock_ms"].extend(observed)
        with connection.cursor() as cur:
            cur.execute("SELECT version(),current_setting('transaction_isolation')")
            version,isolation=cur.fetchone()
        result={"postgres":version,"isolation":isolation,"workers":count,"rounds":20,"warmup":2,"series":data}
        for mode,series in data.items():
            result[mode]={}
            for key,items in series.items():
                result[mode][key]={"p50":round(median(items),2),
                                  "p95":round(sorted(items)[math.ceil(.95*len(items))-1],2)}
        self.write("lock",result)




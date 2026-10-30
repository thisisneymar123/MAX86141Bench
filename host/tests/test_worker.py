import queue
import unittest

from host.worker import SerialWorker, Stopped


class WorkerTests(unittest.TestCase):
    def test_run_always_reports_closed_unverified_if_final_disconnect_raises(self):
        events = queue.Queue()
        worker = SerialWorker(events)
        worker.port = object()
        worker.off_verified = True
        worker.close_requested.set()
        def broken_disconnect(): raise OSError("USB handle failure")
        worker._disconnect = broken_disconnect
        worker.run()
        records = list(events.queue)
        self.assertIn(("closed", False), records)
        self.assertTrue(any(kind == "error" and "USB handle failure" in text
                            for kind, text in records))
        self.assertFalse(worker.off_verified)

    def test_disconnect_clears_port_and_off_proof_on_handle_close_error(self):
        events = queue.Queue()
        worker = SerialWorker(events)
        class BrokenPort:
            def close(self): raise OSError("Driver close failure")
        worker.port = BrokenPort()
        worker.off_verified = True
        worker._safe_off = lambda: True
        with self.assertRaises(OSError): worker._disconnect()
        self.assertIsNone(worker.port)
        self.assertFalse(worker.off_verified)
        self.assertIn(("off", False), list(events.queue))
        self.assertIn(("disconnected", False), list(events.queue))

    def test_queued_stop_cannot_send_a_late_probe(self):
        worker = SerialWorker(queue.Queue())
        worker.submit("capture", settings=None, folder=None)
        worker.stop()
        sent = []
        worker._send = sent.append
        with self.assertRaises(Stopped):
            worker._query("probe", lambda _: True, cancellable=True)
        self.assertEqual(sent, [])

    def test_safe_off_queries_stop_then_fresh_status(self):
        worker = SerialWorker(queue.Queue())
        calls = []
        def query(command, *args, **kwargs):
            calls.append(command)
            if command == "stop": return ["CANCEL stop command"]
            return ["status=power removed workflow=idle",
                    "power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no"]
        worker._query = query
        self.assertTrue(worker._safe_off())
        self.assertEqual(calls, ["stop", "status"])

    def test_closed_port_or_stop_ack_is_not_off_proof(self):
        worker = SerialWorker(queue.Queue())
        worker._query = lambda *a, **kw: ["CANCEL stop command"]
        self.assertFalse(worker._safe_off())
        self.assertFalse(worker.off_verified)

    def test_status_attempted_even_if_stop_reply_times_out(self):
        worker = SerialWorker(queue.Queue())
        calls = []
        def query(command, *args, **kwargs):
            calls.append(command)
            if command == "stop": raise TimeoutError("lost ack")
            return ["status=power removed workflow=idle",
                    "power tca=0x20 ready=yes 3V3D=OFF 5V=OFF off_verified=yes fault_latched=no"]
        worker._query = query
        self.assertTrue(worker._safe_off())
        self.assertEqual(calls, ["stop", "status"])


if __name__ == "__main__": unittest.main()

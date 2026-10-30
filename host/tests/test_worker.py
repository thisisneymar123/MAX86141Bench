import queue
import unittest

from host.worker import SerialWorker, Stopped


class WorkerTests(unittest.TestCase):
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

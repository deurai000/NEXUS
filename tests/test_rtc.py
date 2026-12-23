import asyncio
import unittest
from unittest.mock import patch

from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from PIL import Image

from controllers.rtc import Stream, video_offer


class VideoTest(unittest.IsolatedAsyncioTestCase):
    def test_reject_other_addresses(self):
        sdp = "m=video 9 UDP/TLS/RTP/SAVPF 96\na=recvonly\na=rtcp-mux\n"
        candidate = "a=candidate:1 1 udp 1 192.0.2.1 34567 typ host"
        with self.assertRaises(ValueError):
            video_offer(sdp + candidate, "192.0.2.2")
        with self.assertRaises(ValueError):
            video_offer(sdp + "m=audio 9 RTP/AVP 0\n" + candidate, "192.0.2.1")
        self.assertIn("192.0.2.2", video_offer(sdp + candidate.replace("192.0.2.1", "test.local"), "192.0.2.2"))

    @patch("aioice.ice.get_host_addresses", return_value=["127.0.0.1"])
    async def test_loopback(self, addresses):
        pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        stream = Stream(lambda *_: Image.new("RGB", (320, 180), "red"))
        try:
            receiver = pc.addTransceiver("video", direction="recvonly").receiver
            await pc.setLocalDescription(await pc.createOffer())
            offer = video_offer(pc.localDescription.sdp, "127.0.0.1")
            sdp = await asyncio.to_thread(stream.answer, offer)
            await pc.setRemoteDescription(RTCSessionDescription(sdp=sdp, type="answer"))
            for _ in range(3):
                frame = await asyncio.wait_for(receiver.track.recv(), 6)
                self.assertEqual((frame.width, frame.height), (320, 180))
                self.assertGreater(frame.to_image().getpixel((5, 5))[0], 200)
        finally:
            stream.close()
            await pc.close()

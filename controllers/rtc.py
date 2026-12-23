"""One outbound video track. No relay, audio, data channel or remote input over ICE."""
import asyncio
from fractions import Fraction
import ipaddress
import threading
import time

import av
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.mediastreams import MediaStreamError


def video_offer(sdp, address):
    lines = sdp.splitlines()
    media = [line for line in lines if line.startswith("m=")]
    if (len(media) != 1 or not media[0].startswith("m=video ") or
            "a=recvonly" not in lines or "a=rtcp-mux" not in lines):
        raise ValueError("Expected one receive-only video track")
    # Never initiate ICE checks to arbitrary addresses supplied by a viewer.
    # Browser mDNS names are replaced with the signaling client's address.
    host = str(ipaddress.ip_address(address))
    clean = []
    count = 0
    for line in lines:
        if line.startswith("a=candidate:"):
            fields = line.split()
            if (len(fields) < 8 or fields[1] != "1" or fields[2].lower() != "udp"
                    or fields[6:8] != ["typ", "host"] or count >= 8
                    or not 1024 <= int(fields[5]) <= 65535):
                continue
            if fields[4] != host and not fields[4].endswith(".local"):
                continue
            fields[4] = host
            line = " ".join(fields[:8])
            count += 1
        clean.append(line)
    if not count:
        raise ValueError("No direct route")
    return "\r\n".join(clean) + "\r\n"


class Desktop(VideoStreamTrack):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.start = time.monotonic()
        self.next_frame = self.start

    async def recv(self):
        await asyncio.sleep(max(0, self.next_frame - time.monotonic()))
        quality, fps = self.session.settings
        self.next_frame = time.monotonic() + 1 / fps
        image = await asyncio.to_thread(self.session.capture, self.session, quality)
        if image is None or self.session.stopped.is_set():
            self.session.close()
            raise MediaStreamError
        w, h = image.size
        frame = av.VideoFrame.from_image(image.crop((0, 0, w & ~1, h & ~1)))
        frame.pts = int((time.monotonic() - self.start) * 90000)
        frame.time_base = Fraction(1, 90000)
        return frame


class Stream:
    def __init__(self, capture):
        self.capture = capture
        self.settings = ("balanced", 10)
        self.stopped = threading.Event()
        self.refresh()

    def refresh(self):
        self.deadline = time.monotonic() + 12

    def close(self):
        self.stopped.set()

    def answer(self, offer):
        from concurrent.futures import Future
        answer = Future()

        async def serve():
            pc = RTCPeerConnection(RTCConfiguration(iceServers=[]))
            try:
                await pc.setRemoteDescription(RTCSessionDescription(sdp=offer, type="offer"))
                pc.addTrack(Desktop(self))
                await pc.setLocalDescription(await pc.createAnswer())
                answer.set_result(pc.localDescription.sdp)
                while (not self.stopped.is_set() and time.monotonic() < self.deadline
                       and pc.connectionState not in ("closed", "failed")):
                    await asyncio.sleep(0.1)
            finally:
                self.close()
                await pc.close()

        def run():
            try:
                asyncio.run(serve())
            except Exception as error:
                if not answer.done():
                    answer.set_exception(error)

        threading.Thread(target=run, daemon=True, name="NEXUS video").start()
        try:
            return answer.result(timeout=6)
        except Exception:
            self.close()
            raise

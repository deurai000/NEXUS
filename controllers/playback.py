"""Read-only Windows media session metadata. Playback commands use media keys."""


def _result(operation):
    from winrt.windows.foundation import AsyncStatus

    if operation.wait(0.6) == AsyncStatus.STARTED:
        operation.cancel()
        raise TimeoutError("Media player did not respond")
    return operation.get_results()


def _snapshot(manager):
    session = manager.get_current_session()
    if session is None:
        return {"state": "idle"}
    state = session.get_playback_info().playback_status.name.lower()
    result = {"state": state}
    try:
        props = _result(session.try_get_media_properties_async())
        if props is not None:
            result["title"] = (props.title or "").strip()[:256]
            result["artist"] = (props.artist or "").strip()[:160]
    except Exception:
        # Some players expose playback status but no usable track metadata.
        pass
    return result


def playback_status():
    try:
        from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as SessionManager,
        )

        init_apartment(ApartmentType.MULTI_THREADED)
        try:
            return _snapshot(_result(SessionManager.request_async()))
        finally:
            uninit_apartment()
    except Exception:
        # Missing projections, restricted sessions or a player exiting mid-read
        # must not prevent control of the Windows mixer.
        return {"state": "unavailable"}

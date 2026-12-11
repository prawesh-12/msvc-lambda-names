"""Send pairs of native events that differ only in function names to a Sentry project.

The events already contain function names, so Sentry does not symbolicate them. This tests
Sentry's grouping and Seer on the exact names, without symbolicator.

Usage: python3 -I scripts/send_name_events.py <DSN> <output.json>
The DSN is passed on the command line so it is not stored in the repo.
"""

import json
import sys
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

dsn, out_path = sys.argv[1], sys.argv[2]
u = urlparse(dsn)
key, project_id = u.username, u.path.strip("/")
store_url = f"{u.scheme}://{u.hostname}/api/{project_id}/store/"

SYSTEM = [
    ("RtlUserThreadStart", "ntdll.dll", None, None),
    ("BaseThreadInitThunk", "kernel32.dll", None, None),
]


def frame(function, package, filename=None, lineno=None, in_app=False):
    f = {"function": function, "package": package, "in_app": in_app}
    if filename:
        f["filename"] = filename
        f["lineno"] = lineno
    return f


def stack(app_frames):
    """app_frames is callee last (Sentry order: oldest call first)."""
    frames = [frame(fn, pkg) for fn, pkg, _, _ in SYSTEM]
    for fn, file, line in app_frames:
        frames.append(frame(fn, "Game.exe", file, line, in_app=True))
    return frames


def unreal_base(prefix):
    """A long Unreal-like call chain. prefix makes each case's frames unique."""
    return [
        ("__scrt_common_main_seh", "exe_common.inl", 288),
        ("WinMain", "LaunchWindows.cpp", 266),
        ("LaunchWindowsStartup", "LaunchWindows.cpp", 140),
        ("GuardedMainWrapper", "LaunchWindows.cpp", 112),
        ("GuardedMain", "Launch.cpp", 180),
        ("EngineTick", "Launch.cpp", 62),
        ("FEngineLoop::Tick", "LaunchEngineLoop.cpp", 5915),
        ("UGameEngine::Tick", "GameEngine.cpp", 1830),
        ("UWorld::Tick", "LevelTick.cpp", 1497),
        ("UWorld::RunTickGroup", "LevelTick.cpp", 781),
        ("FTickTaskManager::RunTickGroup", "TickTaskManager.cpp", 1574),
        ("FTickTaskSequencer::ReleaseTickGroup", "TickTaskManager.cpp", 556),
        ("FTaskGraphCompatibilityImplementation::WaitUntilTasksComplete", "TaskGraph.cpp", 2010),
        ("UE::Tasks::Private::FTaskBase::TryExecuteTask", "TaskPrivate.h", 504),
        ("FTickFunctionTask::DoTask", "TickTaskManager.cpp", 284),
        ("FActorTickFunction::ExecuteTick", "Actor.cpp", 1203),
        ("AActor::TickActor", "Actor.cpp", 1173),
        ("UUserWidget::NativeTick", "UserWidget.cpp", 1785),
        (f"U{prefix}Widget::NativeTick", f"{prefix}Widget.cpp", 88),
        (f"U{prefix}Widget::UpdateText", f"{prefix}Widget.cpp", 141),
    ]


CASES = [
    # name, exception type, frames A, frames B
    (
        "screenshot-names-short-stack",
        [("main", "main.cpp", 10),
         ("URGIFriendsScrollingTextHandler::SwitchText", "RGIFriendsScrollingTextHandler.cpp", 52),
         ("URGIFriendsScrollingTextHandler::SwitchText::__l8::<T>::operator()", "RGIFriendsScrollingTextHandler.cpp", 47)],
        [("main", "main.cpp", 10),
         ("URGIFriendsScrollingTextHandler::SwitchText", "RGIFriendsScrollingTextHandler.cpp", 52),
         ("`URGIFriendsScrollingTextHandler::SwitchText'::`8'::<T>::operator()", "RGIFriendsScrollingTextHandler.cpp", 47)],
    ),
    (
        "backtick-only-long-stack",
        unreal_base("Backtick") + [("`FBacktickHelper::Run", "BacktickHelper.cpp", 30)],
        unreal_base("Backtick") + [("FBacktickHelper::Run", "BacktickHelper.cpp", 30)],
    ),
    (
        "struct-names-long-stack",
        unreal_base("Scroll") + [
            ("UScrollHandler::SwitchText", "ScrollHandler.cpp", 52),
            ("`UScrollHandler::SwitchText'::`2'::FLocal::Run", "ScrollHandler.cpp", 31)],
        unreal_base("Scroll") + [
            ("UScrollHandler::SwitchText", "ScrollHandler.cpp", 52),
            ("UScrollHandler::SwitchText::__l2::FLocal::Run", "ScrollHandler.cpp", 31)],
    ),
    (
        "three-frames-differ-long-stack",
        unreal_base("Chat") + [
            ("UChatPanel::Refresh", "ChatPanel.cpp", 70),
            ("`UChatPanel::Refresh'::`2'::FRowBuilder::Build", "ChatPanel.cpp", 40),
            ("`UChatPanel::Refresh'::`2'::FRowBuilder::AddLine", "ChatPanel.cpp", 44),
            ("`UChatPanel::Refresh'::`2'::FRowBuilder::Measure", "ChatPanel.cpp", 48)],
        unreal_base("Chat") + [
            ("UChatPanel::Refresh", "ChatPanel.cpp", 70),
            ("UChatPanel::Refresh::__l2::FRowBuilder::Build", "ChatPanel.cpp", 40),
            ("UChatPanel::Refresh::__l2::FRowBuilder::AddLine", "ChatPanel.cpp", 44),
            ("UChatPanel::Refresh::__l2::FRowBuilder::Measure", "ChatPanel.cpp", 48)],
    ),
]


def send(case, variant, app_frames):
    event_id = uuid.uuid4().hex
    event = {
        "event_id": event_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "platform": "native",
        "level": "fatal",
        "tags": {"case": case, "variant": variant},
        "exception": {"values": [{
            "type": "EXCEPTION_ACCESS_VIOLATION_WRITE",
            "value": "Fatal Error: EXCEPTION_ACCESS_VIOLATION_WRITE",
            "mechanism": {"type": "minidump", "handled": False, "synthetic": True},
            "stacktrace": {"frames": stack(app_frames)},
        }]},
    }
    req = urllib.request.Request(
        store_url,
        data=json.dumps(event).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Sentry-Auth": f"Sentry sentry_version=7, sentry_key={key}, sentry_client=msvc-lambda-names-test/1.0",
        },
    )
    with urllib.request.urlopen(req) as r:
        r.read()
    return event_id


results = []
for case, frames_a, frames_b in CASES:
    a = send(case, "A", frames_a)
    print(f"{case} A {a}", flush=True)
    time.sleep(60)  # let the first event create its issue and reach Seer's index
    b = send(case, "B", frames_b)
    print(f"{case} B {b}", flush=True)
    results.append({"case": case,
                    "A": {"event_id": a, "top_frames": [f[0] for f in frames_a[-3:]]},
                    "B": {"event_id": b, "top_frames": [f[0] for f in frames_b[-3:]]}})
    time.sleep(10)

json.dump(results, open(out_path, "w"), indent=2)

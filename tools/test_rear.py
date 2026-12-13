"""Run host-only checks against the Skyward revision targeted by the patch."""

from pathlib import Path
import subprocess
import sys
import tempfile

PIN = "99785c206255ca791ecbda7babbb6be8f42b0d2b"
PATCH = Path(__file__).resolve().parents[1] / "patches/skyward-madrid.patch"

TESTS = """
#[test]
fn bounded_coordinate_requests() {
    let now = std::time::Instant::now();
    let at = |ms| now + std::time::Duration::from_millis(ms);
    let mut mode = CoordinateRequest::default();
    assert!(mode.due(now));
    assert!(!mode.due(at(999)));
    assert!(mode.due(at(1000)));
    assert!(!mode.due(at(2999)));
    assert!(mode.due(at(3000)));
    assert!(!mode.due(at(10000)));
}

#[test]
fn reports_cancel_requests_until_wake() {
    let now = std::time::Instant::now();
    let mut mode = CoordinateRequest::default();
    assert!(mode.due(now));
    mode.received = true;
    assert!(!mode.due(now + std::time::Duration::from_secs(5)));
    mode = CoordinateRequest::default();
    assert!(mode.due(now));
}

#[test]
fn input_routing() {
    assert!(madrid_input(Some("Xiaomi_Touch_Input_0"), true));
    assert!(!madrid_input(Some("Xiaomi_Touch_Input_1"), true));
    assert!(!madrid_input(Some("Xiaomi_Touch_Input_1"), false));
    assert!(!madrid_input(None, true));
    assert!(madrid_input(Some("gpio-keys"), false));
}
#[test]
fn rear_geometry() {
    let mut source = vec![0u8; 976*596*4];
    for (i, px) in source.chunks_exact_mut(4).enumerate() {
        px.copy_from_slice(&(i as u32).to_le_bytes());
    }
    let mut dst = vec![0; source.len()];
    rotate(&source, &mut dst, 976, 596);
    for (i, px) in dst.chunks_exact(4).enumerate() {
        let expected = (595 - i%596)*976 + i/596;
        assert_eq!(px, (expected as u32).to_le_bytes());
    }
}
"""


def check(upstream, tmp):
    # Apply to a snapshot. Never modify the developer's Skyward checkout.
    src = tmp / "crates/skyward/src"
    for name in ("main", "ui", "input", "surface"):
        path = (tmp / "crates/skyward-ui/src" if name == "surface" else src) / (name + ".rs")
        path.parent.mkdir(parents=True, exist_ok=True)
        spec = PIN + ":" + path.relative_to(tmp).as_posix()
        path.write_bytes(subprocess.check_output(["git", "-C", upstream, "show", spec]))
    subprocess.run(["git", "apply", "--whitespace=error", PATCH], cwd=tmp, check=True)
    rear = (src / "madrid_rear.rs").read_text(encoding="utf8")
    inputs = (src / "input.rs").read_text(encoding="utf8")
    # Only the routing and rotation functions are independent of Android.
    routing = inputs[inputs.index("fn madrid_input"):inputs.index("impl Inputs {")]
    code = routing + rear[rear.index("fn rotate("):] + TESTS
    (tmp / "check.rs").write_text(code, encoding="utf8")
    binary = tmp / ("check.exe" if sys.platform == "win32" else "check")
    subprocess.run(["rustc", "--edition=2024", "--test", "check.rs", "-o", binary],
                   cwd=tmp, check=True)
    subprocess.run([binary], cwd=tmp, check=True)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python tools/test_rear.py <skyward-checkout>")
    with tempfile.TemporaryDirectory() as directory:
        check(Path(sys.argv[1]).resolve(), Path(directory).resolve())

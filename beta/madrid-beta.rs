// SPDX-License-Identifier: AGPL-3.0-or-later
//! Standalone Skyward display diagnostic. No recovery command dispatcher.
#[path = "../input.rs"]
mod input;
#[path = "../madrid_rear.rs"]
mod madrid_rear;

use anyhow::{Result, ensure};
use input::{Event, Inputs};
use skyward_config::{DeviceConfig, ramdisk};
use skyward_ui::{Canvas, Fonts, Rgba, Surface, app::Touch, surface::kms::KmsSurface};
use std::{collections::BTreeMap, path::Path, time::{Duration, Instant}};

fn main() -> Result<()> {
    let root = Path::new("/");
    let cfg = DeviceConfig::load(root.join(ramdisk::CONFIG))?;
    ensure!(cfg.device.codename == "madrid" && cfg.touch.writes.is_empty()
        && cfg.partitions.mounted.is_empty(), "unexpected Madrid diagnostic profile");
    let fonts = Fonts::load(root.join(ramdisk::FONT), 0, root.join(ramdisk::MONO))?;
    let mut front = KmsSurface::open_madrid_front("/dev/dri/card0")?;
    let (w, h) = front.size();
    ensure!((w, h) == (1208, 2624), "unexpected front display");
    let mut page = Canvas::new(w, h);
    let mut rear = madrid_rear::Rear::open(&front);
    let mut inputs = Inputs::open(w, h, Vec::new(), true).ok();
    let mut points = BTreeMap::new();
    let start = Instant::now();
    let mut last = None;
    let mut active = start;
    let mut asleep = false;
    let mint = Rgba::rgb(107, 235, 204);
    let white = Rgba::rgb(239, 245, 250);
    let dim = Rgba::rgb(153, 173, 196);
    loop {
        let mut dirty = false;
        if let Some(dev) = &mut inputs {
            match dev.read() {
                Ok(events) => for event in events {
                    match event {
                        Event::Touch(Touch::Down(id, x, y) | Touch::Move(id, x, y), _at) => {
                            points.insert(id, (x, y));
                        }
                        Event::Touch(Touch::Up(id), _) => { points.remove(&id); }
                        Event::Key(_, false) => continue,
                        Event::Key(_key, true) => {}
                    }
                    dirty = true;
                    active = Instant::now();
                },
                Err(_) => {
                    inputs = None;
                    points.clear();
                    dirty = true;
                }
            }
        }
        let seconds = start.elapsed().as_secs();
        let sleep = active.elapsed() >= Duration::from_secs(60);
        if sleep && !asleep {
            if let Some(display) = &mut rear
                && display.update(&mut front, false, "", None, &fonts).is_err()
            {
                display.stop();
                rear = None;
            }
            front.turn_off()?;
            points.clear();
            last = None;
        }
        asleep = sleep;
        if !sleep && (dirty || last != Some(seconds)) {
            let clock = format!("{:02}:{:02}", seconds / 60 % 100, seconds % 60);
            let battery = skyward_info::battery_now().ok().flatten().map(|b| (b.level, b.charging()));
            if let Some(display) = &mut rear
                && let Err(e) = display.update(&mut front, true, &clock, battery, &fonts)
            {
                eprintln!("rear display: {e:#}");
                display.stop();
                rear = None;
            }
            page.clear(Rgba::rgb(9, 16, 26));
            let cx = w as f32 / 2.;
            let panel = inputs.as_ref().is_some_and(Inputs::has_panel);
            for (label, y, size, color) in [
                ("MADRID    /    BETA 1", 420., 50., mint),
                ("Skyward", 660., 148., white),
                ("Display & touch diagnostics", 820., 58., dim),
                ("DSI-1    1208 x 2624", 1110., 58., white),
                (if rear.is_some() { "DSI-2    976 x 596" } else { "DSI-2    unavailable" }, 1230., 58., white),
                (if panel { "Touch the screen to test" } else { "Waiting for touch input" }, 1550., 56., mint),
                ("Recovery operations disabled", 2200., 52., dim),
            ] {
                page.text_center(&fonts.heading, label, cx, y, size, color);
            }
            page.text_center(&fonts.body, &format!("Elapsed    {clock}"), cx, 2020., 56., white);
            for &(x, y) in points.values() {
                page.fill_circle(x, y, 48., mint);
                page.fill_circle(x, y, 28., Rgba::rgb(9, 16, 26));
            }
            front.present(&page)?;
            front.settle()?;
            last = Some(seconds);
        }
        // Wait on the same wakeful input descriptor that Skyward uses.
        let timeout = if sleep { 500 } else { 100 };
        if let Some(dev) = &inputs {
            let mut poll = libc::pollfd { fd: dev.fd(), events: libc::POLLIN, revents: 0 };
            // SAFETY: one live descriptor and one writable pollfd for this call.
            if unsafe { libc::poll(&mut poll, 1, timeout) } < 0 {
                std::thread::sleep(Duration::from_millis(100));
            }
        } else {
            std::thread::sleep(Duration::from_millis(timeout as u64));
        }
    }
}

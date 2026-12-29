use std::cell::RefCell;

use mod_api::CameraType;

pub const DEFAULT_DISTANCE: f64 = 4.0;
pub const MIN_DISTANCE: f64 = 1.0;
pub const MAX_DISTANCE: f64 = 16.0;
pub const DISTANCE_STEP: f64 = 1.0;
/// How far one mouse unit turns the orbiting camera (freecam's feel).
const TURN: f64 = 0.15;
const MAX_PITCH: f32 = 90.0;

#[derive(Clone, Copy, Debug, PartialEq)]
struct Orbit {
    yaw: f32,
    pitch: f32,
    /// The camera type to go back to when the key is let go.
    view: CameraType,
}

thread_local! {
    static ORBIT: RefCell<Option<Orbit>> = RefCell::new(None);
}

pub fn active() -> bool {
    ORBIT.with_borrow(Option::is_some)
}

pub fn start(yaw: f32, pitch: f32, view: CameraType) {
    ORBIT.with_borrow_mut(|o| {
        *o = Some(Orbit { yaw, pitch, view });
    });
}

pub fn stop() -> Option<CameraType> {
    ORBIT.with_borrow_mut(|o| o.take().map(|o| o.view))
}

/// Turns the orbiting camera instead of the player; true when it took the turn.
pub fn turn(xo: f64, yo: f64) -> bool {
    ORBIT.with_borrow_mut(|o| {
        let Some(orbit) = o.as_mut() else { return false };
        orbit.yaw += (xo * TURN) as f32;
        orbit.pitch = (orbit.pitch + (yo * TURN) as f32).clamp(-MAX_PITCH, MAX_PITCH);
        true
    })
}

pub fn view() -> Option<(f32, f32)> {
    ORBIT.with_borrow(|o| o.map(|o| (o.yaw, o.pitch)))
}

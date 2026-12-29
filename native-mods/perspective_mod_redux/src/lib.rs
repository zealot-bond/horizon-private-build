mod runtime;

use mod_api::{
    self, CameraPoseEvent, CameraType, ClientHost, ClientTickPostEvent, Hooks, KeyRegistration,
    Registrar, RegistrationContext, SettingSpec,
};
use runtime as orbit;

pub use runtime::turn;

const ID: &str = "perspective_mod_redux";
const KEY: &str = "orbit";

#[derive(Default)]
struct Mod;

#[mod_api::horizon_mod]
impl Hooks for Mod {
    fn register(&self, r: &mut dyn Registrar, _: &RegistrationContext) {
        r.register_key_mapping(
            KeyRegistration::new(KEY, "key.keyboard.left.alt")
                .label("key.perspective_mod_redux.orbit"),
        );
        if let Err(error) = r.register_setting(
            SettingSpec::range(
                "distance",
                "perspective_mod_redux.setting.distance",
                orbit::MIN_DISTANCE,
                orbit::MAX_DISTANCE,
                orbit::DISTANCE_STEP,
                orbit::DEFAULT_DISTANCE,
            )
            .tooltip("perspective_mod_redux.setting.distance.tooltip"),
        ) {
            eprintln!("[{ID}] setting refused: {error:?}");
        }
    }

    fn client_tick_post(&self, host: &mut dyn ClientHost, _: &mut ClientTickPostEvent) {
        if host.is_down(ID, KEY) {
            if !orbit::active() {
                let Some(camera) = host.camera() else { return };
                orbit::start(camera.yaw, camera.pitch, host.camera_type());
            }
            host.set_camera_type(CameraType::ThirdPersonBack);
        } else if let Some(view) = orbit::stop() {
            host.set_camera_type(view);
        }
    }

    fn camera_pose(&self, host: &dyn ClientHost, event: &mut CameraPoseEvent<'_>) {
        let Some((yaw, pitch)) = orbit::view() else { return };
        let distance = host
            .setting_f64("distance")
            .filter(|d| d.is_finite())
            .unwrap_or(orbit::DEFAULT_DISTANCE)
            .clamp(orbit::MIN_DISTANCE, orbit::MAX_DISTANCE);
        let direction = |yaw: f32, pitch: f32| -> [f64; 3] {
            let (yaw, pitch) = (f64::from(yaw).to_radians(), f64::from(pitch).to_radians());
            [
                -yaw.sin() * pitch.cos(),
                -pitch.sin(),
                yaw.cos() * pitch.cos(),
            ]
        };
        // The eye the vanilla third-person camera looks at this frame.
        let vanilla = direction(event.yaw, event.pitch);
        let eye = [
            event.position[0] + vanilla[0] * distance,
            event.position[1] + vanilla[1] * distance,
            event.position[2] + vanilla[2] * distance,
        ];
        let view = direction(yaw, pitch);
        *event.position = [
            eye[0] - view[0] * distance,
            eye[1] - view[1] * distance,
            eye[2] - view[2] * distance,
        ];
        event.yaw = yaw;
        event.pitch = pitch;
    }
}

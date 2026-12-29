// Screen container mouse input: the wheel over a slot, and the middle button sort.
fn mw_mouse_pre(
    game: &mut Game<'_>,
    post: &ScreenMousePost,
) -> core::ops::ControlFlow<bool> {
    match post {
        ScreenMousePost::Scroll([_, dy]) => {
            let slot = game.inventory_target().0;
            match crate::game::mousewheelie::scroll(game, *dy as f32, slot) {
                core::ops::ControlFlow::Break(cancel) => core::ops::ControlFlow::Break(cancel),
                core::ops::ControlFlow::Continue(()) => core::ops::ControlFlow::Continue(()),
            }
        }
        ScreenMousePost::Button {
            button,
            pressed: true,
        } if *button == 2 => crate::game::mousewheelie::sort_press(
            game,
            ::winit::event::MouseButton::Middle,
        ),
        _ => core::ops::ControlFlow::Continue(()),
    }
}

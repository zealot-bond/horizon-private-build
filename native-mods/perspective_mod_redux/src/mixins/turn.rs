fn turn(xo: f64, yo: f64) -> ::core::ops::ControlFlow<()> {
    if mod_perspective_mod_redux::turn(xo, yo) {
        ::core::ops::ControlFlow::Break(())
    } else {
        ::core::ops::ControlFlow::Continue(())
    }
}

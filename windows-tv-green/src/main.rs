#![windows_subsystem = "windows"]

use std::path::PathBuf;
use tao::{
    dpi::LogicalSize,
    event::{Event, KeyEvent, WindowEvent},
    event_loop::{ControlFlow, EventLoop},
    keyboard::Key,
    window::{Fullscreen, Theme, WindowBuilder},
};
use wry::{WebContext, WebViewBuilder};

fn main() -> wry::Result<()> {
    let event_loop = EventLoop::new();
    let window = WindowBuilder::new()
        .with_title("TV GREEN")
        .with_inner_size(LogicalSize::new(1280.0, 740.0))
        .with_min_inner_size(LogicalSize::new(820.0, 520.0))
        .with_theme(Some(Theme::Dark))
        .build(&event_loop)
        .expect("failed to create window");

    let data_dir: PathBuf = std::env::var("LOCALAPPDATA")
        .map(PathBuf::from)
        .unwrap_or_else(|_| std::env::temp_dir())
        .join("TV-GREEN")
        .join("WebView2");
    let _ = std::fs::create_dir_all(&data_dir);

    let mut web_context = WebContext::new(Some(data_dir));
    let _webview = WebViewBuilder::with_web_context(&mut web_context)
        .with_url("https://panel.greentv.uk/watch")
        .with_background_color((6, 17, 11, 255))
        .with_autoplay(true)
        .build(&window)?;

    event_loop.run(move |event, _, control_flow| {
        *control_flow = ControlFlow::Wait;
        match event {
            Event::WindowEvent {
                event: WindowEvent::CloseRequested,
                ..
            } => *control_flow = ControlFlow::Exit,
            Event::WindowEvent {
                event:
                    WindowEvent::KeyboardInput {
                        event:
                            KeyEvent {
                                logical_key: Key::F11,
                                state: tao::event::ElementState::Pressed,
                                ..
                            },
                        ..
                    },
                ..
            } => {
                if window.fullscreen().is_some() {
                    window.set_fullscreen(None);
                } else {
                    window.set_fullscreen(Some(Fullscreen::Borderless(None)));
                }
            }
            _ => {}
        }
    });
}

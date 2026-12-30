//! The Mac app: starts the API, which also serves the web app, and shows it in
//! a window.

use std::{
    error::Error,
    fs, mem,
    net::{TcpListener, TcpStream},
    process::{Child, Command, Stdio},
    thread,
    time::{Duration, Instant},
};

use tauri::{
    AppHandle, Manager, Url, WebviewUrl, WebviewWindowBuilder, webview::NewWindowResponse,
};
use tauri_plugin_dialog::DialogExt;

/// Never change this. The window keeps the user's map under its address, so
/// with another port the map would be gone.
const PORT: u16 = 43117;
const START_TIMEOUT: Duration = Duration::from_secs(60);
const API_SETTINGS: &str = include_str!("../../api.env");

/// Starts the API, unless something else has its port. It keeps its files in
/// ~/Library/Application Support/Character Map. That folder and the identifier in
/// tauri.conf.json keep the app's first name, because the user's login and maps
/// are stored under them.
fn start_api(app: &AppHandle) -> Result<Child, Box<dyn Error>> {
    if TcpListener::bind(("127.0.0.1", PORT)).is_err() {
        return Err(format!(
            "Port {PORT} is in use. Quit the program that uses it, which may be another copy of Link, then try again."
        )
        .into());
    }
    // `pnpm start` uses the last packed API and web app.
    let resources = if tauri::is_dev() {
        concat!(env!("CARGO_MANIFEST_DIR"), "/../build").into()
    } else {
        app.path().resource_dir()?
    };
    let folder = app.path().data_dir()?.join("Character Map");
    fs::create_dir_all(&folder)?;
    let settings = API_SETTINGS
        .lines()
        .filter(|line| !line.starts_with('#'))
        .filter_map(|line| line.split_once('='));
    Ok(Command::new(resources.join("api/api"))
        .arg(PORT.to_string())
        .current_dir(folder)
        // Not this app's own variables: an API key among them would replace
        // the login.
        .env_clear()
        .env("HOME", app.path().home_dir()?)
        .env("TMPDIR", app.path().temp_dir()?)
        .envs(settings)
        .env("PROMPTS_DIR", resources.join("api/_internal/prompts"))
        .env("WEB_DIR", resources.join("web"))
        .stdin(Stdio::piped())
        .spawn()?)
}

fn wait_until_ready(api: &mut Child) -> Result<(), Box<dyn Error>> {
    let start = Instant::now();
    while start.elapsed() < START_TIMEOUT && api.try_wait()?.is_none() {
        if TcpStream::connect(("127.0.0.1", PORT)).is_ok() {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(100));
    }
    Err("Its server did not start.".into())
}

/// Opens a link in the user's own browser.
fn open_in_browser(url: &Url) {
    if ["http", "https"].contains(&url.scheme()) {
        let _ = tauri_plugin_opener::open_url(url, None::<&str>);
    }
}

fn open_window(app: &AppHandle) -> Result<(), Box<dyn Error>> {
    let home: Url = format!("http://127.0.0.1:{PORT}/").parse()?;
    let origin = home.origin();
    WebviewWindowBuilder::new(app, "main", WebviewUrl::External(home))
        .title("Link")
        .inner_size(1440.0, 900.0)
        // This is asked about every link, also those for a new window.
        .on_navigation(move |url| {
            let is_ours = url.origin() == origin;
            if !is_ours {
                open_in_browser(url);
            }
            is_ours
        })
        // The ChatGPT sign-in.
        .on_new_window(|url, _| {
            open_in_browser(&url);
            NewWindowResponse::Deny
        })
        .build()?;
    Ok(())
}

fn start(app: &AppHandle) -> Result<(), Box<dyn Error>> {
    let mut api = start_api(app)?;
    wait_until_ready(&mut api)?;
    open_window(app)?;
    // The API stops when its input closes. Left open here, that is when this
    // app ends, even if it crashes.
    mem::forget(api);
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let app = app.handle().clone();
            // Beside the main thread, which has to stay free for the app.
            thread::spawn(move || {
                if let Err(error) = start(&app) {
                    app.dialog()
                        .message(error.to_string())
                        .title("Link could not start")
                        .blocking_show();
                    app.exit(1);
                }
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("the app could not run");
}

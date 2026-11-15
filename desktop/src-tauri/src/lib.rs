mod vault;

use portable_pty::{native_pty_system, CommandBuilder, MasterPty, PtySize};
use serde_json::Value;
use std::io::{Read, Write};
use std::process::Command;
use std::sync::Arc;
use std::thread;
use tauri::image::Image;
use tauri::{AppHandle, Emitter, Manager, State, Theme, WebviewWindow};
use tauri_plugin_opener::OpenerExt;
use vault::{ApiDetail, SavedApi, VaultEntry, VaultEntryDetail, ValueSnapshot};

const APP_ICON_PNG: &[u8] = include_bytes!("../icons/128x128.png");

fn apply_app_icon(win: &WebviewWindow) {
    // Prefer the bundled PNG via Tauri — avoid custom Win32 ICON_BIG hacks that can AV.
    if let Ok(icon) = Image::from_bytes(APP_ICON_PNG) {
        let _ = win.set_icon(icon);
    }
}

struct ShellSession {
    writer: Box<dyn Write + Send>,
    master: Box<dyn MasterPty + Send>,
}

struct AppState {
    shell: parking_lot::Mutex<Option<ShellSession>>,
}

fn looks_like_rae_root(dir: &std::path::Path) -> bool {
    dir.join("src").join("reverse_api").exists() && dir.join("pyproject.toml").exists()
}

fn repo_root() -> Option<std::path::PathBuf> {
    // Installed / portable override.
    if let Ok(home) = std::env::var("RAE_HOME") {
        let home = std::path::PathBuf::from(home.trim());
        if looks_like_rae_root(&home) {
            return Some(home);
        }
    }

    let exe_dir = std::env::current_exe().ok()?.parent()?.to_path_buf();

    // Walk up from the binary (dev: target/debug, install: Program Files / LocalAppData).
    let mut dir = exe_dir.clone();
    for _ in 0..8 {
        if looks_like_rae_root(&dir) {
            return Some(dir);
        }
        // Tauri resource bundle: <app>/resources/rae
        let bundled = dir.join("resources").join("rae");
        if looks_like_rae_root(&bundled) {
            return Some(bundled);
        }
        // Some NSIS layouts place resources beside the exe without nesting.
        let sibling = dir.join("rae");
        if looks_like_rae_root(&sibling) {
            return Some(sibling);
        }
        if !dir.pop() {
            break;
        }
    }

    // Dev fallback: desktop/src-tauri → repo root.
    let manifest = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let staged = manifest.join("resources").join("rae");
    if looks_like_rae_root(&staged) {
        return Some(staged);
    }
    let root = manifest.parent()?.parent()?.to_path_buf();
    if looks_like_rae_root(&root) {
        Some(root)
    } else {
        None
    }
}

fn bundled_tools_dir() -> Option<std::path::PathBuf> {
    let exe_dir = std::env::current_exe().ok()?.parent()?.to_path_buf();
    let mut dir = exe_dir;
    for _ in 0..6 {
        let tools = dir.join("resources").join("tools");
        if tools.join("uv").join("uv.exe").is_file() || tools.join("node").join("node.exe").is_file() {
            return Some(tools);
        }
        let sibling = dir.join("tools");
        if sibling.join("uv").join("uv.exe").is_file() || sibling.join("node").join("node.exe").is_file() {
            return Some(sibling);
        }
        if !dir.pop() {
            break;
        }
    }
    let staged = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("resources")
        .join("tools");
    if staged.join("uv").join("uv.exe").is_file() || staged.join("node").join("node.exe").is_file() {
        Some(staged)
    } else {
        None
    }
}

/// Elevated Windows processes often lose the user PATH (where `uv` usually lives).
fn refresh_path_from_user_env() {
    #[cfg(target_os = "windows")]
    {
        let output = Command::new("powershell")
            .args([
                "-NoProfile",
                "-Command",
                "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')",
            ])
            .output();
        if let Ok(out) = output {
            if out.status.success() {
                let merged = String::from_utf8_lossy(&out.stdout).trim().to_string();
                if !merged.is_empty() {
                    // SAFETY: single-threaded at startup / before spawn; PATH is process-global.
                    unsafe { std::env::set_var("PATH", &merged) };
                }
            }
        }
    }
}

/// Prefer tools shipped inside the installer (`resources/tools/{uv,node}`).
fn prepend_bundled_tools_to_path() {
    let Some(tools) = bundled_tools_dir() else {
        return;
    };
    let mut prefix: Vec<std::path::PathBuf> = Vec::new();
    let uv_dir = tools.join("uv");
    let node_dir = tools.join("node");
    if uv_dir.join("uv.exe").is_file() || uv_dir.join("uv").is_file() {
        prefix.push(uv_dir);
    }
    if node_dir.join("node.exe").is_file() || node_dir.join("node").is_file() {
        prefix.push(node_dir);
    }
    if prefix.is_empty() {
        return;
    }
    let existing = std::env::var_os("PATH").unwrap_or_default();
    let mut parts: Vec<std::path::PathBuf> = prefix;
    parts.extend(std::env::split_paths(&existing));
    let joined = std::env::join_paths(parts).unwrap_or_else(|_| existing);
    // SAFETY: called once at startup before spawning child processes.
    unsafe { std::env::set_var("PATH", joined) };
}

fn find_uv() -> Result<std::path::PathBuf, String> {
    refresh_path_from_user_env();
    prepend_bundled_tools_to_path();

    if let Some(tools) = bundled_tools_dir() {
        let bundled = tools.join("uv").join("uv.exe");
        if bundled.is_file() {
            return Ok(bundled);
        }
        let bundled_unix = tools.join("uv").join("uv");
        if bundled_unix.is_file() {
            return Ok(bundled_unix);
        }
    }

    if let Ok(path_os) = std::env::var("PATH") {
        for dir in std::env::split_paths(&path_os) {
            for name in ["uv.exe", "uv"] {
                let candidate = dir.join(name);
                if candidate.is_file() {
                    return Ok(candidate);
                }
            }
        }
    }
    if let Some(home) = dirs::home_dir() {
        let extras = [
            home.join(".local").join("bin").join("uv.exe"),
            home.join(".cargo").join("bin").join("uv.exe"),
            home.join("anaconda3").join("Scripts").join("uv.exe"),
            home.join("AppData")
                .join("Local")
                .join("Programs")
                .join("Python")
                .join("Scripts")
                .join("uv.exe"),
        ];
        for candidate in extras {
            if candidate.is_file() {
                return Ok(candidate);
            }
        }
    }
    Err("could not find uv (installer should ship resources/tools/uv; or install uv from https://docs.astral.sh/uv/)".into())
}

fn run_uv_rae(args: &[&str], extra_env: &[(&str, &str)]) -> Result<String, String> {
    let root = repo_root().ok_or_else(|| "could not locate reverse-api-engineer repo root".to_string())?;
    let uv = find_uv()?;
    let mut cmd = Command::new(&uv);
    cmd.arg("run")
        .arg("reverse-api-engineer")
        .args(args)
        .current_dir(&root);
    for (k, v) in extra_env {
        cmd.env(k, v);
    }
    let output = cmd
        .output()
        .map_err(|e| format!("failed to run uv ({}): {e}", uv.display()))?;
    let stdout = String::from_utf8_lossy(&output.stdout).to_string();
    let stderr = String::from_utf8_lossy(&output.stderr).to_string();
    if stdout.trim().is_empty() && !output.status.success() {
        return Err(if stderr.trim().is_empty() {
            format!("rae exited {}", output.status)
        } else {
            stderr
        });
    }
    Ok(stdout)
}

#[cfg(target_os = "windows")]
fn is_elevated() -> bool {
    Command::new("net")
        .arg("session")
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .map(|s| s.success())
        .unwrap_or(false)
}

#[cfg(not(target_os = "windows"))]
fn is_elevated() -> bool {
    // Desktop primary target is Windows elevation; allow embedded shell elsewhere.
    true
}

#[tauri::command]
fn doctor(strict: bool, headless: bool, api_key: Option<String>) -> Result<Value, String> {
    let mut args = vec!["doctor", "--json"];
    if strict {
        args.push("--strict");
    }
    if headless {
        args.push("--headless");
    }
    let resolved = match api_key.filter(|k| !k.is_empty()) {
        Some(k) => Some(("ANTHROPIC_API_KEY".to_string(), k)),
        None => vault::active_secret()?.map(|(entry, secret)| (entry.env_var, secret)),
    };
    let env: Vec<(&str, &str)> = resolved
        .as_ref()
        .map(|(k, v)| vec![(k.as_str(), v.as_str())])
        .unwrap_or_default();
    let raw = run_uv_rae(&args, &env)?;
    serde_json::from_str(&raw).map_err(|e| format!("invalid doctor JSON: {e}\n{raw}"))
}

#[tauri::command]
fn mark_onboarding_complete() -> Result<Value, String> {
    let raw = run_uv_rae(&["doctor", "--json", "--mark-complete", "--headless"], &[])?;
    serde_json::from_str(&raw).map_err(|e| format!("invalid doctor JSON: {e}\n{raw}"))
}

#[tauri::command]
fn reset_onboarding() -> Result<Value, String> {
    let raw = run_uv_rae(&["doctor", "--json", "--reset-onboarding", "--headless"], &[])?;
    serde_json::from_str(&raw).map_err(|e| format!("invalid doctor JSON: {e}\n{raw}"))
}

#[tauri::command]
fn local_llm_providers() -> Result<Value, String> {
    let raw = run_uv_rae(&["local-llm", "providers", "--json"], &[])?;
    serde_json::from_str(&raw).map_err(|e| format!("invalid local-llm providers JSON: {e}\n{raw}"))
}

#[tauri::command]
fn local_llm_list(provider: String, host: Option<String>, port: Option<u16>) -> Result<Value, String> {
    let host = host.unwrap_or_else(|| "127.0.0.1".into());
    let mut args = vec![
        "local-llm".to_string(),
        "list".to_string(),
        "--provider".to_string(),
        provider,
        "--host".to_string(),
        host,
        "--json".to_string(),
    ];
    if let Some(p) = port {
        args.push("--port".to_string());
        args.push(p.to_string());
    }
    let arg_refs: Vec<&str> = args.iter().map(|s| s.as_str()).collect();
    let raw = run_uv_rae(&arg_refs, &[])?;
    let value: Value =
        serde_json::from_str(&raw).map_err(|e| format!("invalid local-llm list JSON: {e}\n{raw}"))?;
    if value.get("ok") == Some(&Value::Bool(false)) {
        let err = value
            .get("error")
            .and_then(|v| v.as_str())
            .unwrap_or("failed to list local models");
        return Err(err.to_string());
    }
    Ok(value)
}

#[tauri::command]
fn local_llm_save(
    provider: String,
    model: String,
    host: Option<String>,
    port: Option<u16>,
) -> Result<Value, String> {
    let host = host.unwrap_or_else(|| "127.0.0.1".into());
    let mut args = vec![
        "local-llm".to_string(),
        "save".to_string(),
        "--provider".to_string(),
        provider,
        "--model".to_string(),
        model,
        "--host".to_string(),
        host,
        "--json".to_string(),
    ];
    if let Some(p) = port {
        args.push("--port".to_string());
        args.push(p.to_string());
    }
    let arg_refs: Vec<&str> = args.iter().map(|s| s.as_str()).collect();
    let raw = run_uv_rae(&arg_refs, &[])?;
    let value: Value =
        serde_json::from_str(&raw).map_err(|e| format!("invalid local-llm save JSON: {e}\n{raw}"))?;
    if value.get("ok") == Some(&Value::Bool(false)) {
        let err = value
            .get("error")
            .and_then(|v| v.as_str())
            .unwrap_or("failed to save local LLM settings");
        return Err(err.to_string());
    }
    Ok(value)
}

#[tauri::command]
fn local_llm_use_cloud(sdk: Option<String>) -> Result<Value, String> {
    let sdk = sdk.unwrap_or_else(|| "claude".into());
    let raw = run_uv_rae(&["local-llm", "use-cloud", "--sdk", &sdk, "--json"], &[])?;
    let value: Value =
        serde_json::from_str(&raw).map_err(|e| format!("invalid local-llm use-cloud JSON: {e}\n{raw}"))?;
    if value.get("ok") == Some(&Value::Bool(false)) {
        let err = value
            .get("error")
            .and_then(|v| v.as_str())
            .unwrap_or("failed to switch to cloud SDK");
        return Err(err.to_string());
    }
    Ok(value)
}

#[tauri::command]
fn open_chrome_remote_debugging(app: AppHandle) -> Result<(), String> {
    app.opener()
        .open_url("chrome://inspect/#remote-debugging", None::<&str>)
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
fn elevation_status() -> Value {
    serde_json::json!({ "elevated": is_elevated() })
}

#[tauri::command]
fn clipboard_write(text: String) -> Result<(), String> {
    let mut clipboard = arboard::Clipboard::new().map_err(|e| e.to_string())?;
    clipboard.set_text(text).map_err(|e| e.to_string())
}

#[tauri::command]
fn clipboard_read() -> Result<String, String> {
    let mut clipboard = arboard::Clipboard::new().map_err(|e| e.to_string())?;
    clipboard.get_text().map_err(|e| e.to_string())
}

#[tauri::command]
fn restart_as_administrator() -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        if is_elevated() {
            return Err("already running as administrator".into());
        }
        let exe = std::env::current_exe().map_err(|e| e.to_string())?;
        let cwd = repo_root()
            .or_else(|| exe.parent().map(|p| p.to_path_buf()))
            .unwrap_or_else(|| std::path::PathBuf::from("."));
        let exe_str = exe.to_string_lossy().replace('\'', "''");
        let cwd_str = cwd.to_string_lossy().replace('\'', "''");
        let args: Vec<String> = std::env::args().skip(1).collect();
        let arg_line = if args.is_empty() {
            String::new()
        } else {
            let joined = args
                .iter()
                .map(|a| format!("'{}'", a.replace('\'', "''")))
                .collect::<Vec<_>>()
                .join(",");
            format!(" -ArgumentList {joined}")
        };
        // -ErrorAction Stop: if the user cancels UAC, PowerShell fails and we keep this process alive.
        let ps = format!(
            "Start-Process -FilePath '{exe_str}' -WorkingDirectory '{cwd_str}' -Verb RunAs{arg_line} -ErrorAction Stop"
        );
        let output = Command::new("powershell")
            .args(["-NoProfile", "-Command", &ps])
            .output()
            .map_err(|e| format!("UAC relaunch failed: {e}"))?;
        if !output.status.success() {
            let err = String::from_utf8_lossy(&output.stderr);
            let err = if err.trim().is_empty() {
                String::from_utf8_lossy(&output.stdout).to_string()
            } else {
                err.to_string()
            };
            return Err(if err.trim().is_empty() {
                "UAC cancelled or elevation failed — app stayed open".into()
            } else {
                format!("elevation failed: {}", err.trim())
            });
        }
        std::process::exit(0);
    }
    #[cfg(not(target_os = "windows"))]
    {
        Err("restart as administrator is only implemented on Windows".into())
    }
}

#[tauri::command]
fn start_embedded_shell(
    app: AppHandle,
    state: State<'_, Arc<AppState>>,
    api_key: Option<String>,
    cols: u16,
    rows: u16,
) -> Result<(), String> {
    let root = repo_root().ok_or_else(|| "could not locate repo root".to_string())?;
    if state.shell.lock().is_some() {
        return Err("shell already running".into());
    }

    let uv = find_uv()?;
    let pty_system = native_pty_system();
    let pair = pty_system
        .openpty(PtySize {
            rows: rows.max(10),
            cols: cols.max(40),
            pixel_width: 0,
            pixel_height: 0,
        })
        .map_err(|e| format!("openpty: {e}"))?;

    let mut cmd = CommandBuilder::new(uv);
    cmd.arg("run");
    cmd.arg("reverse-api-engineer");
    cmd.cwd(root);
    if let Ok(path) = std::env::var("PATH") {
        cmd.env("PATH", path);
    }
    let resolved = match api_key.filter(|k| !k.is_empty()) {
        Some(k) => Some(("ANTHROPIC_API_KEY".to_string(), k)),
        None => vault::active_secret()?.map(|(entry, secret)| (entry.env_var, secret)),
    };
    if let Some((env_var, key)) = resolved {
        cmd.env(env_var, key);
    }
    cmd.env("TERM", "xterm-256color");
    cmd.env("COLORTERM", "truecolor");

    let _child = pair
        .slave
        .spawn_command(cmd)
        .map_err(|e| format!("spawn shell: {e}"))?;
    drop(pair.slave);

    let mut reader = pair
        .master
        .try_clone_reader()
        .map_err(|e| format!("clone reader: {e}"))?;
    let writer = pair
        .master
        .take_writer()
        .map_err(|e| format!("take writer: {e}"))?;

    *state.shell.lock() = Some(ShellSession {
        writer,
        master: pair.master,
    });

    let app_handle = app.clone();
    let state_reader = Arc::clone(&state);
    thread::spawn(move || {
        let mut buf = [0u8; 4096];
        loop {
            match reader.read(&mut buf) {
                Ok(0) => break,
                Ok(n) => {
                    let chunk = String::from_utf8_lossy(&buf[..n]).to_string();
                    let _ = app_handle.emit("shell-output", chunk);
                }
                Err(_) => break,
            }
        }
        let _ = app_handle.emit("shell-exit", ());
        state_reader.shell.lock().take();
    });

    Ok(())
}

#[tauri::command]
fn write_shell(state: State<'_, Arc<AppState>>, data: String) -> Result<(), String> {
    let mut slot = state.shell.lock();
    let session = slot.as_mut().ok_or_else(|| "shell not running".to_string())?;
    session
        .writer
        .write_all(data.as_bytes())
        .map_err(|e| format!("write: {e}"))?;
    session.writer.flush().map_err(|e| format!("flush: {e}"))?;
    Ok(())
}

#[tauri::command]
fn resize_shell(state: State<'_, Arc<AppState>>, cols: u16, rows: u16) -> Result<(), String> {
    let slot = state.shell.lock();
    let session = slot.as_ref().ok_or_else(|| "shell not running".to_string())?;
    session
        .master
        .resize(PtySize {
            rows: rows.max(10),
            cols: cols.max(40),
            pixel_width: 0,
            pixel_height: 0,
        })
        .map_err(|e| format!("resize: {e}"))?;
    Ok(())
}

#[tauri::command]
fn stop_shell(state: State<'_, Arc<AppState>>) -> Result<(), String> {
    state.shell.lock().take();
    Ok(())
}

#[tauri::command]
fn vault_list() -> Result<ValueSnapshot, String> {
    vault::snapshot()
}

#[tauri::command]
fn vault_get(id: String) -> Result<VaultEntryDetail, String> {
    vault::get_detail(&id)
}

#[tauri::command]
fn vault_create(
    name: String,
    provider: String,
    secret: String,
    notes: String,
) -> Result<VaultEntry, String> {
    vault::create_entry(name, provider, secret, notes)
}

#[tauri::command]
fn vault_update(
    id: String,
    name: Option<String>,
    provider: Option<String>,
    secret: Option<String>,
    notes: Option<String>,
) -> Result<VaultEntry, String> {
    vault::update_entry(&id, name, provider, secret, notes)
}

#[tauri::command]
fn vault_delete(id: String) -> Result<(), String> {
    vault::delete_entry(&id)
}

#[tauri::command]
fn vault_move(id: String, direction: String) -> Result<Vec<VaultEntry>, String> {
    vault::move_entry(&id, &direction)
}

#[tauri::command]
fn vault_set_active(id: String) -> Result<(), String> {
    vault::set_active(&id)
}

#[tauri::command]
fn apis_list() -> Result<Vec<SavedApi>, String> {
    vault::list_saved_apis()
}

#[tauri::command]
fn apis_forget(run_id: String) -> Result<(), String> {
    vault::forget_saved_api(&run_id)
}

#[tauri::command]
fn apis_detail(run_id: String) -> Result<ApiDetail, String> {
    vault::get_api_detail(&run_id)
}

#[tauri::command]
fn apis_open_folder(app: AppHandle, path: String) -> Result<(), String> {
    let p = std::path::PathBuf::from(&path);
    if !p.exists() {
        return Err(format!("path does not exist: {path}"));
    }
    app.opener()
        .open_path(path, None::<&str>)
        .map_err(|e| e.to_string())?;
    Ok(())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let state = Arc::new(AppState {
        shell: parking_lot::Mutex::new(None),
    });

    tauri::Builder::default()
        .plugin(tauri_plugin_opener::init())
        .manage(state)
        .setup(|app| {
            refresh_path_from_user_env();
            prepend_bundled_tools_to_path();
            if let Some(win) = app.get_webview_window("main") {
                let _ = win.set_theme(Some(Theme::Dark));
                let _ = win.maximize();
                if is_elevated() {
                    let _ = win.set_title("rae (admin)");
                }
                // Title bar + Windows taskbar (ICON_BIG) — embedded bundle icon is not enough alone.
                apply_app_icon(&win);
            }
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            doctor,
            mark_onboarding_complete,
            reset_onboarding,
            local_llm_providers,
            local_llm_list,
            local_llm_save,
            local_llm_use_cloud,
            open_chrome_remote_debugging,
            elevation_status,
            clipboard_write,
            clipboard_read,
            restart_as_administrator,
            start_embedded_shell,
            write_shell,
            resize_shell,
            stop_shell,
            vault_list,
            vault_get,
            vault_create,
            vault_update,
            vault_delete,
            vault_move,
            vault_set_active,
            apis_list,
            apis_forget,
            apis_detail,
            apis_open_folder
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

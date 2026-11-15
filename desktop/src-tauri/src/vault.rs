//! Persistent vaults:
//! - API keys (secrets in vault.secrets.json so they survive without keyring)
//! - Generated API clients (from ~/.reverse-api/history.json)

use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use uuid::Uuid;

const INDEX_NAME: &str = "vault.json";
const SECRETS_NAME: &str = "vault.secrets.json";

#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultEntry {
    pub id: String,
    pub name: String,
    pub provider: String,
    pub env_var: String,
    pub notes: String,
    pub hint: String,
    pub created_at: String,
    pub updated_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(rename_all = "camelCase")]
struct VaultIndex {
    active_id: Option<String>,
    entries: Vec<VaultEntry>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct VaultEntryDetail {
    #[serde(flatten)]
    pub entry: VaultEntry,
    pub secret: String,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ValueSnapshot {
    pub active_id: Option<String>,
    pub entries: Vec<VaultEntry>,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SavedApi {
    pub run_id: String,
    pub name: String,
    pub prompt: String,
    pub url: Option<String>,
    pub mode: Option<String>,
    pub model: Option<String>,
    pub language: Option<String>,
    pub timestamp: Option<String>,
    pub script_path: Option<String>,
    pub script_dir: Option<String>,
    pub exists: bool,
}

#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ApiDetail {
    pub api: SavedApi,
    pub client_source: Option<String>,
    pub example_usage: Option<String>,
    pub readme: Option<String>,
    pub how_to_use: Vec<String>,
    pub files: Vec<String>,
}

fn now_iso() -> String {
    let secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    format!("{secs}")
}

fn vault_dir() -> Result<PathBuf, String> {
    let home = dirs::home_dir().ok_or_else(|| "could not resolve home directory".to_string())?;
    let dir = home.join(".reverse-api");
    fs::create_dir_all(&dir).map_err(|e| format!("mkdir vault dir: {e}"))?;
    Ok(dir)
}

fn index_path() -> Result<PathBuf, String> {
    Ok(vault_dir()?.join(INDEX_NAME))
}

fn secrets_path() -> Result<PathBuf, String> {
    Ok(vault_dir()?.join(SECRETS_NAME))
}

fn history_path() -> Result<PathBuf, String> {
    Ok(vault_dir()?.join("history.json"))
}

fn load_index() -> Result<VaultIndex, String> {
    let path = index_path()?;
    if !path.exists() {
        return Ok(VaultIndex::default());
    }
    let raw = fs::read_to_string(&path).map_err(|e| format!("read vault: {e}"))?;
    serde_json::from_str(&raw).map_err(|e| format!("parse vault: {e}"))
}

fn save_index(index: &VaultIndex) -> Result<(), String> {
    let path = index_path()?;
    let raw = serde_json::to_string_pretty(index).map_err(|e| e.to_string())?;
    fs::write(&path, raw).map_err(|e| format!("write vault: {e}"))
}

fn load_secrets() -> Result<HashMap<String, String>, String> {
    let path = secrets_path()?;
    if !path.exists() {
        return Ok(HashMap::new());
    }
    let raw = fs::read_to_string(&path).map_err(|e| format!("read secrets: {e}"))?;
    serde_json::from_str(&raw).map_err(|e| format!("parse secrets: {e}"))
}

fn save_secrets(map: &HashMap<String, String>) -> Result<(), String> {
    let path = secrets_path()?;
    let raw = serde_json::to_string_pretty(map).map_err(|e| e.to_string())?;
    fs::write(&path, raw).map_err(|e| format!("write secrets: {e}"))?;
    // Best-effort: hide from casual directory listing on Windows.
    #[cfg(target_os = "windows")]
    {
        let _ = std::process::Command::new("attrib")
            .args(["+H", &path.to_string_lossy()])
            .status();
    }
    Ok(())
}

fn set_secret(id: &str, secret: &str) -> Result<(), String> {
    let mut map = load_secrets()?;
    map.insert(id.to_string(), secret.to_string());
    save_secrets(&map)
}

fn get_secret(id: &str) -> Result<String, String> {
    let map = load_secrets()?;
    map.get(id)
        .cloned()
        .ok_or_else(|| format!("secret not found for {id} — re-add the key in the vault"))
}

fn delete_secret(id: &str) -> Result<(), String> {
    let mut map = load_secrets()?;
    map.remove(id);
    save_secrets(&map)
}

fn hint_for(secret: &str) -> String {
    let trimmed = secret.trim();
    if trimmed.is_empty() {
        return "(empty)".into();
    }
    let chars: Vec<char> = trimmed.chars().collect();
    if chars.len() <= 8 {
        return "********".into();
    }
    let head: String = chars.iter().take(6).collect();
    let tail: String = chars.iter().rev().take(4).rev().collect();
    format!("{head}...{tail}")
}

fn default_env_var(provider: &str) -> String {
    match provider {
        "claude" | "anthropic" => "ANTHROPIC_API_KEY".into(),
        "opencode" => "OPENCODE_API_KEY".into(),
        "copilot" => "GITHUB_COPILOT_TOKEN".into(),
        "cursor" => "CURSOR_API_KEY".into(),
        other => format!("{}_API_KEY", other.to_uppercase()),
    }
}

pub fn snapshot() -> Result<ValueSnapshot, String> {
    let index = load_index()?;
    Ok(ValueSnapshot {
        active_id: index.active_id,
        entries: index.entries,
    })
}

pub fn get_detail(id: &str) -> Result<VaultEntryDetail, String> {
    let index = load_index()?;
    let entry = index
        .entries
        .into_iter()
        .find(|e| e.id == id)
        .ok_or_else(|| format!("vault entry not found: {id}"))?;
    let secret = get_secret(id)?;
    Ok(VaultEntryDetail { entry, secret })
}

pub fn create_entry(
    name: String,
    provider: String,
    secret: String,
    notes: String,
) -> Result<VaultEntry, String> {
    let name = name.trim().to_string();
    let secret = secret.trim().to_string();
    if name.is_empty() {
        return Err("name is required".into());
    }
    if secret.is_empty() {
        return Err("secret is required".into());
    }
    let provider = if provider.trim().is_empty() {
        "claude".into()
    } else {
        provider.trim().to_lowercase()
    };
    let id = Uuid::new_v4().to_string();
    let stamp = now_iso();
    let entry = VaultEntry {
        id: id.clone(),
        name,
        env_var: default_env_var(&provider),
        provider,
        notes: notes.trim().to_string(),
        hint: hint_for(&secret),
        created_at: stamp.clone(),
        updated_at: stamp,
    };
    set_secret(&id, &secret)?;
    let mut index = load_index()?;
    index.active_id = Some(id.clone());
    index.entries.push(entry.clone());
    save_index(&index)?;
    Ok(entry)
}

pub fn update_entry(
    id: &str,
    name: Option<String>,
    provider: Option<String>,
    secret: Option<String>,
    notes: Option<String>,
) -> Result<VaultEntry, String> {
    let mut index = load_index()?;
    let entry = index
        .entries
        .iter_mut()
        .find(|e| e.id == id)
        .ok_or_else(|| format!("vault entry not found: {id}"))?;

    if let Some(n) = name {
        let n = n.trim().to_string();
        if n.is_empty() {
            return Err("name cannot be empty".into());
        }
        entry.name = n;
    }
    if let Some(p) = provider {
        let p = p.trim().to_lowercase();
        if !p.is_empty() {
            entry.provider = p.clone();
            entry.env_var = default_env_var(&p);
        }
    }
    if let Some(n) = notes {
        entry.notes = n;
    }
    if let Some(s) = secret {
        let s = s.trim().to_string();
        if s.is_empty() {
            return Err("secret cannot be empty".into());
        }
        set_secret(id, &s)?;
        entry.hint = hint_for(&s);
    }
    entry.updated_at = now_iso();
    let out = entry.clone();
    save_index(&index)?;
    Ok(out)
}

pub fn delete_entry(id: &str) -> Result<(), String> {
    let mut index = load_index()?;
    let before = index.entries.len();
    index.entries.retain(|e| e.id != id);
    if index.entries.len() == before {
        return Err(format!("vault entry not found: {id}"));
    }
    if index.active_id.as_deref() == Some(id) {
        index.active_id = index.entries.first().map(|e| e.id.clone());
    }
    delete_secret(id)?;
    save_index(&index)?;
    Ok(())
}

pub fn move_entry(id: &str, direction: &str) -> Result<Vec<VaultEntry>, String> {
    let mut index = load_index()?;
    let idx = index
        .entries
        .iter()
        .position(|e| e.id == id)
        .ok_or_else(|| format!("vault entry not found: {id}"))?;
    let swap_with = match direction {
        "up" if idx > 0 => idx - 1,
        "down" if idx + 1 < index.entries.len() => idx + 1,
        "up" | "down" => return Ok(index.entries),
        other => return Err(format!("direction must be up or down, got {other}")),
    };
    index.entries.swap(idx, swap_with);
    save_index(&index)?;
    Ok(index.entries)
}

pub fn set_active(id: &str) -> Result<(), String> {
    let mut index = load_index()?;
    if !index.entries.iter().any(|e| e.id == id) {
        return Err(format!("vault entry not found: {id}"));
    }
    index.active_id = Some(id.to_string());
    save_index(&index)
}

pub fn active_secret() -> Result<Option<(VaultEntry, String)>, String> {
    let index = load_index()?;
    let Some(id) = index.active_id.clone() else {
        return Ok(None);
    };
    let entry = index
        .entries
        .into_iter()
        .find(|e| e.id == id)
        .ok_or_else(|| "active vault entry missing from index".to_string())?;
    let secret = get_secret(&id)?;
    Ok(Some((entry, secret)))
}

fn guess_language(path: &Path) -> Option<String> {
    match path.extension().and_then(|e| e.to_str())? {
        "py" => Some("python".into()),
        "ts" => Some("typescript".into()),
        "js" | "mjs" => Some("javascript".into()),
        "go" => Some("go".into()),
        "java" => Some("java".into()),
        "cs" => Some("csharp".into()),
        "php" => Some("php".into()),
        "rb" => Some("ruby".into()),
        "c" | "h" => Some("c".into()),
        "ps1" | "psm1" => Some("powershell".into()),
        _ => None,
    }
}

fn client_candidates() -> &'static [&'static str] {
    &[
        "api_client.py",
        "api_client.ts",
        "api_client.js",
        "api_client.go",
        "api_client.java",
        "api_client.cs",
        "api_client.php",
        "api_client.rb",
        "api_client.ps1",
        "client.py",
        "client.ts",
        "client.js",
    ]
}

fn find_client_in_dir(dir: &Path) -> Option<PathBuf> {
    for name in client_candidates() {
        let p = dir.join(name);
        if p.is_file() {
            return Some(p);
        }
    }
    // Any source-looking file as a last resort (skip README / examples).
    let Ok(rd) = fs::read_dir(dir) else {
        return None;
    };
    let mut files: Vec<PathBuf> = rd
        .flatten()
        .map(|e| e.path())
        .filter(|p| p.is_file())
        .collect();
    files.sort();
    files.into_iter().find(|p| {
        let name = p
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("")
            .to_lowercase();
        if name.starts_with("readme") || name.starts_with("example") || name.starts_with("req") {
            return false;
        }
        matches!(
            p.extension().and_then(|e| e.to_str()),
            Some("py" | "ts" | "js" | "mjs" | "go" | "java" | "cs" | "php" | "rb" | "ps1")
        )
    })
}

fn title_from_prompt(prompt: &str, run_id: &str) -> String {
    let cleaned = prompt
        .lines()
        .map(str::trim)
        .find(|l| {
            !l.is_empty()
                && !l.starts_with('<')
                && !l.starts_with('#')
                && !l.eq_ignore_ascii_case("build a")
        })
        .unwrap_or(prompt.trim());
    // Prefer a URL if present in the prompt.
    if let Some(url) = cleaned.split_whitespace().find(|t| t.starts_with("http")) {
        let host = url
            .trim_end_matches(|c| c == '/' || c == ')' || c == ']' || c == '"' || c == '\'')
            .to_string();
        return host.chars().take(72).collect();
    }
    let snippet: String = cleaned.chars().take(72).collect();
    if snippet.trim().is_empty() {
        run_id.to_string()
    } else {
        snippet
    }
}

fn prompt_from_messages(run_id: &str) -> (String, Option<String>, Option<String>) {
    let path = vault_dir()
        .ok()
        .map(|d| d.join("runs").join("messages").join(format!("{run_id}.jsonl")));
    let Some(path) = path.filter(|p| p.is_file()) else {
        return (String::new(), None, None);
    };
    let Ok(raw) = fs::read_to_string(&path) else {
        return (String::new(), None, None);
    };
    let mut prompt = String::new();
    let mut url = None;
    let mut timestamp = None;
    for line in raw.lines() {
        let Ok(v) = serde_json::from_str::<Value>(line) else {
            continue;
        };
        if timestamp.is_none() {
            timestamp = v
                .get("timestamp")
                .and_then(|t| t.as_str())
                .map(|s| s.to_string());
        }
        let ty = v.get("type").and_then(|t| t.as_str()).unwrap_or("");
        if ty == "prompt" {
            if let Some(content) = v.get("content").and_then(|c| c.as_str()) {
                prompt = content.to_string();
                if let Some(u) = content.split_whitespace().find(|t| t.starts_with("http")) {
                    url = Some(
                        u.trim_end_matches(|c| {
                            c == '/' || c == ')' || c == ']' || c == '"' || c == '\''
                        })
                        .to_string(),
                    );
                }
                break;
            }
        }
    }
    (prompt, url, timestamp)
}

fn saved_api_from_history_row(row: &Value) -> Option<SavedApi> {
    let run_id = row.get("run_id").and_then(|v| v.as_str())?.to_string();
    if run_id.is_empty() {
        return None;
    }
    let mut prompt = row
        .get("prompt")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let paths = row.get("paths").cloned().unwrap_or(Value::Null);
    let mut script_path = paths
        .get("script_path")
        .and_then(|v| v.as_str())
        .map(|s| s.to_string());
    let mut script_dir = script_path
        .as_ref()
        .and_then(|p| Path::new(p).parent().map(|d| d.to_string_lossy().to_string()))
        .filter(|s| !s.is_empty());

    // Fall back to the standard runs/scripts/<id> folder.
    if script_dir.is_none() {
        if let Ok(dir) = vault_dir() {
            let candidate = dir.join("runs").join("scripts").join(&run_id);
            if candidate.is_dir() {
                script_dir = Some(candidate.to_string_lossy().to_string());
                if script_path.is_none() {
                    script_path = find_client_in_dir(&candidate).map(|p| p.to_string_lossy().to_string());
                }
            }
        }
    } else if let Some(ref dir) = script_dir {
        if script_path.as_ref().map(|p| !Path::new(p).exists()).unwrap_or(true) {
            if let Some(found) = find_client_in_dir(Path::new(dir)) {
                script_path = Some(found.to_string_lossy().to_string());
            }
        }
    }

    if prompt.trim().is_empty() {
        let (msg_prompt, _, _) = prompt_from_messages(&run_id);
        if !msg_prompt.is_empty() {
            prompt = msg_prompt;
        }
    }

    let exists = script_path
        .as_ref()
        .map(|p| Path::new(p).exists())
        .unwrap_or(false);
    let language = script_path
        .as_ref()
        .and_then(|p| guess_language(Path::new(p)));
    let name = title_from_prompt(&prompt, &run_id);
    Some(SavedApi {
        run_id,
        name,
        prompt,
        url: row
            .get("url")
            .and_then(|v| v.as_str())
            .map(|s| s.to_string())
            .or_else(|| {
                let (_, u, _) = prompt_from_messages(
                    row.get("run_id").and_then(|v| v.as_str()).unwrap_or(""),
                );
                u
            }),
        mode: row.get("mode").and_then(|v| v.as_str()).map(|s| s.to_string()),
        model: row.get("model").and_then(|v| v.as_str()).map(|s| s.to_string()),
        language,
        timestamp: row
            .get("timestamp")
            .and_then(|v| v.as_str())
            .map(|s| s.to_string()),
        script_path,
        script_dir,
        exists,
    })
}

fn saved_api_from_run_dir(run_id: &str, script_dir: &Path) -> SavedApi {
    let (prompt, url, timestamp) = prompt_from_messages(run_id);
    let script_path = find_client_in_dir(script_dir).map(|p| p.to_string_lossy().to_string());
    let exists = script_path
        .as_ref()
        .map(|p| Path::new(p).exists())
        .unwrap_or(false);
    let language = script_path
        .as_ref()
        .and_then(|p| guess_language(Path::new(p)));
    let name = title_from_prompt(&prompt, run_id);
    SavedApi {
        run_id: run_id.to_string(),
        name,
        prompt,
        url,
        mode: Some("run".into()),
        model: None,
        language,
        timestamp,
        script_path,
        script_dir: Some(script_dir.to_string_lossy().to_string()),
        exists,
    }
}

/// Merge history.json with on-disk runs under ~/.reverse-api/runs/scripts.
pub fn list_saved_apis() -> Result<Vec<SavedApi>, String> {
    let mut by_id: HashMap<String, SavedApi> = HashMap::new();

    let path = history_path()?;
    if path.exists() {
        let raw = fs::read_to_string(&path).map_err(|e| format!("read history: {e}"))?;
        if let Ok(rows) = serde_json::from_str::<Vec<Value>>(&raw) {
            for row in rows {
                if let Some(api) = saved_api_from_history_row(&row) {
                    by_id.insert(api.run_id.clone(), api);
                }
            }
        }
    }

    if let Ok(scripts_root) = vault_dir().map(|d| d.join("runs").join("scripts")) {
        if scripts_root.is_dir() {
            if let Ok(rd) = fs::read_dir(&scripts_root) {
                for ent in rd.flatten() {
                    let p = ent.path();
                    if !p.is_dir() {
                        continue;
                    }
                    let run_id = ent.file_name().to_string_lossy().to_string();
                    if run_id.is_empty() {
                        continue;
                    }
                    by_id
                        .entry(run_id.clone())
                        .and_modify(|existing| {
                            if existing.script_dir.is_none() {
                                existing.script_dir = Some(p.to_string_lossy().to_string());
                            }
                            if existing.script_path.as_ref().map(|sp| !Path::new(sp).exists()).unwrap_or(true)
                            {
                                if let Some(found) = find_client_in_dir(&p) {
                                    existing.script_path = Some(found.to_string_lossy().to_string());
                                    existing.exists = true;
                                    existing.language = guess_language(&found);
                                }
                            }
                            if existing.prompt.trim().is_empty() {
                                let (prompt, url, ts) = prompt_from_messages(&run_id);
                                if !prompt.is_empty() {
                                    existing.prompt = prompt;
                                    existing.name = title_from_prompt(&existing.prompt, &run_id);
                                }
                                if existing.url.is_none() {
                                    existing.url = url;
                                }
                                if existing.timestamp.is_none() {
                                    existing.timestamp = ts;
                                }
                            }
                        })
                        .or_insert_with(|| saved_api_from_run_dir(&run_id, &p));
                }
            }
        }
    }

    let forgotten = load_forgotten().unwrap_or_default();
    let mut out: Vec<SavedApi> = by_id
        .into_values()
        .filter(|a| !forgotten.iter().any(|id| id == &a.run_id))
        .collect();
    out.sort_by(|a, b| {
        // Prefer entries that have real client files, then newest timestamp.
        b.exists.cmp(&a.exists).then_with(|| {
            b.timestamp
                .as_deref()
                .unwrap_or("")
                .cmp(a.timestamp.as_deref().unwrap_or(""))
                .then_with(|| b.run_id.cmp(&a.run_id))
        })
    });
    Ok(out)
}

fn forgotten_path() -> Result<PathBuf, String> {
    Ok(vault_dir()?.join("apis.forgotten.json"))
}

fn load_forgotten() -> Result<Vec<String>, String> {
    let path = forgotten_path()?;
    if !path.exists() {
        return Ok(vec![]);
    }
    let raw = fs::read_to_string(&path).map_err(|e| format!("read forgotten: {e}"))?;
    serde_json::from_str(&raw).map_err(|e| format!("parse forgotten: {e}"))
}

fn save_forgotten(ids: &[String]) -> Result<(), String> {
    let path = forgotten_path()?;
    let raw = serde_json::to_string_pretty(ids).map_err(|e| e.to_string())?;
    fs::write(&path, raw).map_err(|e| format!("write forgotten: {e}"))
}

pub fn forget_saved_api(run_id: &str) -> Result<(), String> {
    let path = history_path()?;
    if path.exists() {
        let raw = fs::read_to_string(&path).map_err(|e| format!("read history: {e}"))?;
        if let Ok(mut rows) = serde_json::from_str::<Vec<Value>>(&raw) {
            let before = rows.len();
            rows.retain(|r| r.get("run_id").and_then(|v| v.as_str()) != Some(run_id));
            if rows.len() != before {
                let out = serde_json::to_string_pretty(&rows).map_err(|e| e.to_string())?;
                fs::write(&path, out).map_err(|e| format!("write history: {e}"))?;
            }
        }
    }
    let mut forgotten = load_forgotten()?;
    if !forgotten.iter().any(|id| id == run_id) {
        forgotten.push(run_id.to_string());
        save_forgotten(&forgotten)?;
    }
    Ok(())
}

fn read_text_capped(path: &Path, max_chars: usize) -> Option<String> {
    let raw = fs::read_to_string(path).ok()?;
    if raw.chars().count() <= max_chars {
        Some(raw)
    } else {
        let clipped: String = raw.chars().take(max_chars).collect();
        Some(format!("{clipped}\n\n… truncated …"))
    }
}

fn how_to_use(language: Option<&str>, script_path: Option<&str>, script_dir: Option<&str>) -> Vec<String> {
    let dir = script_dir.unwrap_or(".");
    let file = script_path
        .and_then(|p| Path::new(p).file_name().map(|f| f.to_string_lossy().to_string()))
        .unwrap_or_else(|| "api_client".into());
    match language.unwrap_or("") {
        "python" => vec![
            format!("cd {dir}"),
            "pip install -r requirements.txt   # if present".into(),
            "python example_usage.py".into(),
            format!("# or: python {file}"),
        ],
        "typescript" => vec![
            format!("cd {dir}"),
            "npm install   # if package.json present".into(),
            "npx tsx example_usage.ts".into(),
        ],
        "javascript" => vec![
            format!("cd {dir}"),
            "node example_usage.js".into(),
        ],
        "go" => vec![
            format!("cd {dir}"),
            "go run .".into(),
        ],
        "powershell" => vec![
            format!("cd {dir}"),
            format!(".\\{file}"),
        ],
        other if !other.is_empty() => vec![
            format!("cd {dir}"),
            format!("Open {file} and follow README.md in that folder."),
        ],
        _ => vec![
            format!("cd {dir}"),
            "Open README.md and example_usage.* in the client folder.".into(),
        ],
    }
}

pub fn get_api_detail(run_id: &str) -> Result<ApiDetail, String> {
    let apis = list_saved_apis()?;
    let api = apis
        .into_iter()
        .find(|a| a.run_id == run_id)
        .ok_or_else(|| format!("saved API not found: {run_id}"))?;

    let dir = api
        .script_dir
        .as_ref()
        .map(PathBuf::from)
        .or_else(|| {
            api.script_path
                .as_ref()
                .and_then(|p| Path::new(p).parent().map(|d| d.to_path_buf()))
        });

    let mut files = Vec::new();
    let mut client_source = None;
    let mut example_usage = None;
    let mut readme = None;

    if let Some(ref d) = dir {
        if d.is_dir() {
            if let Ok(rd) = fs::read_dir(d) {
                for ent in rd.flatten() {
                    let p = ent.path();
                    if p.is_file() {
                        files.push(p.file_name().unwrap_or_default().to_string_lossy().to_string());
                    }
                }
            }
            files.sort();
            if let Some(ref sp) = api.script_path {
                client_source = read_text_capped(Path::new(sp), 12_000);
            }
            for name in ["example_usage.py", "example_usage.ts", "example_usage.js", "example_usage.go", "example_usage.ps1"] {
                let p = d.join(name);
                if p.exists() {
                    example_usage = read_text_capped(&p, 6_000);
                    break;
                }
            }
            let readme_path = d.join("README.md");
            if readme_path.exists() {
                readme = read_text_capped(&readme_path, 8_000);
            }
        }
    }

    let how = how_to_use(
        api.language.as_deref(),
        api.script_path.as_deref(),
        api.script_dir.as_deref(),
    );

    Ok(ApiDetail {
        api,
        client_source,
        example_usage,
        readme,
        how_to_use: how,
        files,
    })
}

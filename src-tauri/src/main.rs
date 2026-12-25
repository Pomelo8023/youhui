// Prevents additional console window on Windows in release, DO NOT REMOVE!!
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::process::{Command, Child};
use std::sync::Mutex;
use std::path::PathBuf;
use std::fs;
use serde::{Deserialize, Serialize};
use tauri::Manager;

// 界面层配置（端口、ComfyUI 路径、是否允许局域网访问）
// 单独存 ui-config.json：以前和后端 config.json 共用同一个文件，界面一保存就把
// 后端的 api_key / output_dir 等字段整文件覆盖掉了
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(default)]
struct AppConfig {
    comfyui_path: String,
    backend_port: u16,
    comfyui_port: u16,
    auto_start_backend: bool,
    auto_start_comfyui: bool,
    /// 是否允许手机/局域网其它设备访问。默认 false：后端只监听 127.0.0.1
    lan_access: bool,
}

impl Default for AppConfig {
    fn default() -> Self {
        AppConfig {
            comfyui_path: String::new(),
            backend_port: 8001,
            comfyui_port: 8188,
            auto_start_backend: true,
            auto_start_comfyui: false,
            lan_access: false,
        }
    }
}

// 应用状态
struct AppState {
    backend_process: Mutex<Option<Child>>,
    comfyui_process: Mutex<Option<Child>>,
    config: Mutex<AppConfig>,
}

// 获取应用数据目录
fn get_app_data_dir() -> PathBuf {
    if let Ok(local_app_data) = std::env::var("LOCALAPPDATA") {
        let dir = PathBuf::from(local_app_data).join("PomeloWorkstation");
        fs::create_dir_all(&dir).ok();
        return dir;
    }
    PathBuf::from(".")
}

// 初始化应用数据（把resources中的backend.exe和dist复制到应用数据目录）
fn init_app_data() -> Result<(), String> {
    let app_data_dir = get_app_data_dir();
    let backend_exe = app_data_dir.join("backend.exe");
    let dist_dir = app_data_dir.join("dist");

    // 按资源指纹判断：原来"存在就跳过"会导致升级后永远跑第一次的旧 backend.exe/dist
    let stamp_file = app_data_dir.join(".resources-version");
    let stamp = resource_stamp();
    let installed = fs::read_to_string(&stamp_file).unwrap_or_default();
    if backend_exe.exists() && dist_dir.exists() && installed.trim() == stamp {
        println!("[初始化] 应用数据已是最新，跳过复制");
        return Ok(());
    }

    println!("[初始化] 应用数据需要更新，正在覆盖旧资源...");

    // 源目录：便携版把 backend.exe/dist 放在 exe 同级；安装版放在 resources 子目录
    let exe_dir = get_exe_dir();
    let src_root = if exe_dir.join("backend.exe").exists() {
        exe_dir.clone()
    } else {
        exe_dir.join("resources")
    };
    let src_backend = src_root.join("backend.exe");
    let src_dist = src_root.join("dist");

    // 指纹变了就必须真覆盖：原来的"只补缺失"会让 index.html 永远停在旧版本
    let mut backend_stale = false;
    if src_backend.exists() {
        // 旧后端可能还占着文件句柄，先尝试删掉再复制
        let _ = fs::remove_file(&backend_exe);
        match fs::copy(&src_backend, &backend_exe) {
            Ok(_) => println!("[初始化] backend.exe 已更新"),
            Err(e) => {
                // 覆盖失败不能写指纹：否则下次启动会误判“已是最新”，永久用旧 backend
                backend_stale = true;
                println!("[初始化] backend.exe 覆盖失败（继续用旧的，下次启动重试）: {}", e);
            }
        }
    }

    if src_dist.exists() {
        // dist 里的文件名带 hash，整目录重建才不会新旧混杂
        let _ = fs::remove_dir_all(&dist_dir);
        copy_dir_all(&src_dist, &dist_dir).map_err(|e| format!("复制dist失败: {}", e))?;
        println!("[初始化] dist 已更新");
    }

    if backend_stale {
        // 保留旧指纹的缺失状态，强制下次启动重新尝试覆盖
        let _ = fs::remove_file(&stamp_file);
        println!("[初始化] 资源未完全更新，已跳过指纹写入");
    } else {
        fs::write(&stamp_file, &stamp).ok();
        println!("[初始化] 应用数据初始化完成（{}）", stamp);
    }
    Ok(())
}

/// 资源指纹：backend.exe 与 dist/index.html 的大小 + 修改时间
fn resource_stamp() -> String {
    let mut dir = get_exe_dir();
    if !dir.join("backend.exe").exists() && dir.join("resources").join("backend.exe").exists() {
        dir = dir.join("resources");
    }
    let file_stamp = |p: PathBuf| -> String {
        match fs::metadata(&p) {
            Ok(m) => {
                let secs = m
                    .modified()
                    .ok()
                    .and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok())
                    .map(|d| d.as_secs())
                    .unwrap_or(0);
                format!("{}-{}", m.len(), secs)
            }
            Err(_) => "0-0".to_string(),
        }
    };
    format!(
        "{}_{}",
        file_stamp(dir.join("backend.exe")),
        file_stamp(dir.join("dist").join("index.html"))
    )
}

// 递归复制目录
fn copy_dir_all(src: &PathBuf, dst: &PathBuf) -> std::io::Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let path = entry.path();
        let dest_path = dst.join(entry.file_name());
        if path.is_dir() {
            copy_dir_all(&path, &dest_path)?;
        } else {
            fs::copy(&path, &dest_path)?;
        }
    }
    Ok(())
}

// 界面层配置文件路径：与后端 config.json 分开，互不覆盖
fn get_config_path() -> PathBuf {
    get_app_data_dir().join("ui-config.json")
}

// 加载配置
fn load_config() -> AppConfig {
    let config_path = get_config_path();
    if config_path.exists() {
        if let Ok(content) = fs::read_to_string(&config_path) {
            if let Ok(config) = serde_json::from_str::<AppConfig>(&content) {
                return config;
            }
        }
    }
    // 兼容老版本：界面字段曾经直接写在后端 config.json 里。
    // 只有文件里出现界面层字段才认（否则那是纯后端配置，不能被当界面配置默认值落盘）
    let legacy_path = get_app_data_dir().join("config.json");
    if let Ok(content) = fs::read_to_string(&legacy_path) {
        if let Ok(value) = serde_json::from_str::<serde_json::Value>(&content) {
            let ui_keys = [
                "backend_port",
                "comfyui_path",
                "auto_start_backend",
                "auto_start_comfyui",
            ];
            if ui_keys.iter().any(|k| value.get(*k).is_some()) {
                if let Ok(config) = serde_json::from_value::<AppConfig>(value) {
                    let _ = save_config(&config);
                    return config;
                }
            }
        }
    }
    AppConfig::default()
}

// 保存配置
fn save_config(config: &AppConfig) -> Result<(), String> {
    let config_path = get_config_path();
    let content = serde_json::to_string_pretty(config).map_err(|e| e.to_string())?;
    fs::write(&config_path, content).map_err(|e| e.to_string())?;
    Ok(())
}

// 获取exe所在目录
fn get_exe_dir() -> PathBuf {
    if let Ok(exe_path) = std::env::current_exe() {
        if let Some(parent) = exe_path.parent() {
            return parent.to_path_buf();
        }
    }
    std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."))
}

// 启动FastAPI后端
#[tauri::command]
fn start_backend(state: tauri::State<AppState>) -> Result<String, String> {
    start_backend_inner(&state)
}

fn start_backend_inner(state: &AppState) -> Result<String, String> {
    let mut process = state.backend_process.lock().unwrap();
    // 已有进程时先确认它还活着：崩掉/端口冲突退出后，不能继续骗前端“已在运行”
    if let Some(child) = process.as_mut() {
        match child.try_wait() {
            Ok(None) => return Ok("后端已在运行".to_string()),
            _ => {
                *process = None;
            }
        }
    }

    let app_data_dir = get_app_data_dir();
    let exe_dir = get_exe_dir();
    // 监听地址由这里显式传：
    // - 默认只绑 127.0.0.1，局域网里的其它设备连不上（不看后端 config.json 里旧的 host）
    // - 用户在「设置 → 手机访问」里打开开关（lan_access）才绑 0.0.0.0
    let (port, lan_access) = {
        let cfg = state.config.lock().unwrap();
        (cfg.backend_port, cfg.lan_access)
    };
    let host = if lan_access { "0.0.0.0" } else { "127.0.0.1" };
    let port_arg = port.to_string();
    let listen = ["--host", host, "--port", port_arg.as_str()];

    // 优先级：应用数据目录 > exe目录 > backend目录（python模式）
    let backend_exe = app_data_dir.join("backend.exe");
    let exe_backend = exe_dir.join("backend.exe");
    let backend_dir = exe_dir.join("backend");

    let child = if backend_exe.exists() {
        // 使用应用数据目录中的backend.exe
        println!("[后端] 使用应用数据目录的backend.exe，监听 {}:{}", host, port);
        Command::new(&backend_exe)
            .current_dir(&app_data_dir)
            .args(listen)
            .spawn()
            .map_err(|e| format!("启动backend.exe失败: {}", e))?
    } else if exe_backend.exists() {
        // 使用exe目录中的backend.exe
        println!("[后端] 使用exe目录的backend.exe，监听 {}:{}", host, port);
        Command::new(&exe_backend)
            .current_dir(&exe_dir)
            .args(listen)
            .spawn()
            .map_err(|e| format!("启动backend.exe失败: {}", e))?
    } else if backend_dir.exists() {
        // 使用python启动
        println!("[后端] 使用python模式启动，监听 {}:{}", host, port);
        let python_path = exe_dir.join("comfyui").join("python_embeded").join("python.exe");
        let python = if python_path.exists() {
            python_path.to_string_lossy().to_string()
        } else {
            "python".to_string()
        };
        Command::new(&python)
            .arg("main.py")
            .args(listen)
            .current_dir(&backend_dir)
            .spawn()
            .map_err(|e| format!("启动后端失败: {}", e))?
    } else {
        return Err("未找到backend.exe或backend目录".to_string());
    };

    *process = Some(child);
    Ok("后端启动成功".to_string())
}

// 结束进程树：onefile 的 backend.exe 是“引导进程+子进程”，只杀父会留下真正监听端口的子进程
fn kill_process_tree(child: &mut Child) {
    let pid = child.id();
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x08000000;
        let _ = Command::new("taskkill")
            .args(["/PID", &pid.to_string(), "/T", "/F"])
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

// 停止FastAPI后端
#[tauri::command]
fn stop_backend(state: tauri::State<AppState>) -> Result<String, String> {
    let mut process = state.backend_process.lock().unwrap();
    if let Some(mut child) = process.take() {
        kill_process_tree(&mut child);
        Ok("后端已停止".to_string())
    } else {
        Ok("后端未运行".to_string())
    }
}

// 获取后端状态
#[tauri::command]
fn get_backend_status(state: tauri::State<AppState>) -> String {
    let mut process = state.backend_process.lock().unwrap();
    if let Some(child) = process.as_mut() {
        // 进程已退出（端口冲突、启动失败）时不能继续报 running
        match child.try_wait() {
            Ok(None) => return "running".to_string(),
            _ => {
                *process = None;
            }
        }
    }
    "stopped".to_string()
}

// 启动ComfyUI
#[tauri::command]
fn start_comfyui(state: tauri::State<AppState>) -> Result<String, String> {
    let mut process = state.comfyui_process.lock().unwrap();
    if let Some(child) = process.as_mut() {
        match child.try_wait() {
            Ok(None) => return Ok("ComfyUI已在运行".to_string()),
            _ => {
                *process = None;
            }
        }
    }

    let config = state.config.lock().unwrap().clone();
    let comfyui_path = if !config.comfyui_path.is_empty() {
        PathBuf::from(&config.comfyui_path)
    } else {
        get_exe_dir().join("comfyui").join("ComfyUI")
    };

    if !comfyui_path.exists() {
        return Err(format!("未找到ComfyUI目录: {}，请在设置中配置路径", comfyui_path.display()));
    }

    let python_path = comfyui_path.parent().unwrap().join("python_embeded").join("python.exe");
    let python = if python_path.exists() {
        python_path.to_string_lossy().to_string()
    } else {
        "python".to_string()
    };

    let port = config.comfyui_port.to_string();

    let child = Command::new(&python)
        .args(&[
            "-s",
            "main.py",
            "--windows-standalone-build",
            "--listen",
            "127.0.0.1",
            "--port",
            &port,
            "--force-fp16",
            "--cache-classic",
            "--enable-cors-header",  // 启用CORS，允许跨域请求
        ])
        .current_dir(&comfyui_path)
        .spawn()
        .map_err(|e| format!("启动ComfyUI失败: {}", e))?;

    *process = Some(child);
    Ok("ComfyUI启动成功".to_string())
}

// 停止ComfyUI
#[tauri::command]
fn stop_comfyui(state: tauri::State<AppState>) -> Result<String, String> {
    let mut process = state.comfyui_process.lock().unwrap();
    if let Some(mut child) = process.take() {
        kill_process_tree(&mut child);
        Ok("ComfyUI已停止".to_string())
    } else {
        Ok("ComfyUI未运行".to_string())
    }
}

// 获取ComfyUI状态
#[tauri::command]
fn get_comfyui_status(state: tauri::State<AppState>) -> String {
    let mut process = state.comfyui_process.lock().unwrap();
    if let Some(child) = process.as_mut() {
        match child.try_wait() {
            Ok(None) => return "running".to_string(),
            _ => {
                *process = None;
            }
        }
    }
    "stopped".to_string()
}

// 获取配置
#[tauri::command]
fn get_config(state: tauri::State<AppState>) -> AppConfig {
    state.config.lock().unwrap().clone()
}

// 保存配置
#[tauri::command]
fn set_config(state: tauri::State<AppState>, config: AppConfig) -> Result<String, String> {
    *state.config.lock().unwrap() = config.clone();
    save_config(&config)?;
    Ok("配置保存成功".to_string())
}

// 开关局域网访问：保存到界面配置，并重启后端让监听地址生效
#[tauri::command]
fn set_lan_access(state: tauri::State<AppState>, enabled: bool) -> Result<AppConfig, String> {
    let cfg = {
        let mut guard = state.config.lock().unwrap();
        guard.lan_access = enabled;
        guard.clone()
    };
    save_config(&cfg)?;

    {
        let mut process = state.backend_process.lock().unwrap();
        if let Some(mut child) = process.take() {
            kill_process_tree(&mut child);
        }
    }
    start_backend_inner(&state)?;
    Ok(cfg)
}

// 获取应用信息
#[tauri::command]
fn get_app_info() -> serde_json::Value {
    let exe_dir = get_exe_dir();
    let config = load_config();
    serde_json::json!({
        "exe_dir": exe_dir.to_string_lossy(),
        "backend_exe": exe_dir.join("backend.exe").exists(),
        "backend_dir": exe_dir.join("backend").exists(),
        "dist_dir": exe_dir.join("dist").exists(),
        "comfyui_configured": !config.comfyui_path.is_empty(),
        "comfyui_exists": if !config.comfyui_path.is_empty() {
            PathBuf::from(&config.comfyui_path).exists()
        } else {
            exe_dir.join("comfyui").join("ComfyUI").exists()
        },
        "backend_port": config.backend_port,
        "comfyui_port": config.comfyui_port,
        "lan_access": config.lan_access,
    })
}

fn main() {
    let config = load_config();

    tauri::Builder::default()
        .manage(AppState {
            backend_process: Mutex::new(None),
            comfyui_process: Mutex::new(None),
            config: Mutex::new(config),
        })
        .invoke_handler(tauri::generate_handler![
            start_backend,
            stop_backend,
            get_backend_status,
            start_comfyui,
            stop_comfyui,
            get_comfyui_status,
            get_config,
            set_config,
            set_lan_access,
            get_app_info,
        ])
        .setup(|app| {
            println!("[柚绘工作台] 应用启动成功");
            println!("[柚绘工作台] 数据目录: {}", get_app_data_dir().display());

            // 首次启动/资源更新时解压 backend.exe 与 dist
            if let Err(e) = init_app_data() {
                eprintln!("[初始化] 应用数据初始化失败: {}", e);
            }

            // 自动拉起后端：打包版没有外部批处理脚本，少了这步窗口能开、接口全 404
            match start_backend(app.state()) {
                Ok(msg) => println!("[后端] {}", msg),
                Err(e) => eprintln!("[后端] 自动启动失败: {}（可在设置里手动重试）", e),
            }

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| {
            // 关闭窗口时不能把后端落下：否则下次启动端口被占、旧进程还在跑旧代码
            if matches!(
                event,
                tauri::RunEvent::ExitRequested { .. } | tauri::RunEvent::Exit
            ) {
                let state = app_handle.state::<AppState>();
                {
                    let mut guard = state.backend_process.lock().unwrap();
                    if let Some(mut child) = guard.take() {
                        kill_process_tree(&mut child);
                    }
                }
                {
                    let mut guard = state.comfyui_process.lock().unwrap();
                    if let Some(mut child) = guard.take() {
                        kill_process_tree(&mut child);
                    }
                }
            }
        });
}

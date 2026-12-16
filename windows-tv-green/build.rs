use std::env;
use std::fs;
use std::path::PathBuf;
use std::process::Command;

fn main() {
    println!("cargo:rerun-if-changed=icon.ico");
    let target = env::var("TARGET").unwrap_or_default();
    if !target.contains("windows") {
        return;
    }
    let out_dir = PathBuf::from(env::var("OUT_DIR").unwrap());
    let rc_path = out_dir.join("app.rc");
    let res_path = out_dir.join("app.o");
    let ico = PathBuf::from(env::var("CARGO_MANIFEST_DIR").unwrap()).join("icon.ico");
    let rc = format!(
        r#"1 ICON "{}"
1 VERSIONINFO
FILEVERSION 1,0,0,0
PRODUCTVERSION 1,0,0,0
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904b0"
    BEGIN
      VALUE "CompanyName", "MTK MEDIA"
      VALUE "FileDescription", "TV GREEN for Windows"
      VALUE "FileVersion", "1.0.0"
      VALUE "ProductName", "TV GREEN"
      VALUE "ProductVersion", "1.0.0"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
"#,
        ico.display().to_string().replace('\\', "\\\\")
    );
    fs::write(&rc_path, rc).unwrap();
    let status = Command::new("x86_64-w64-mingw32-windres")
        .args([
            rc_path.to_str().unwrap(),
            "-O",
            "coff",
            "-o",
            res_path.to_str().unwrap(),
        ])
        .status()
        .expect("windres failed");
    assert!(status.success(), "windres exited with failure");
    println!("cargo:rustc-link-arg={}", res_path.display());
}

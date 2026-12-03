"""Script automatizado para generar el ejecutable (.exe) y el instalador de Galería de Tiro 3D."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parent
    dist_dir = root / "dist"
    app_dir = dist_dir / "GaleriaDeTiro3D"
    exe_file = app_dir / "GaleriaDeTiro3D.exe"

    print("=" * 60)
    print("🚀 COMPILANDO GALERÍA DE TIRO 3D (PYINSTALLER)")
    print("=" * 60)

    # 1. Compilar con PyInstaller usando el archivo .spec
    spec_path = root / "GaleriaDeTiro3D.spec"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        str(spec_path),
    ]

    result = subprocess.run(cmd, cwd=root)
    if result.returncode != 0:
        print("\n❌ Error durante la compilación con PyInstaller.")
        sys.exit(result.returncode)

    if not exe_file.exists():
        print(f"\n❌ No se encontró el ejecutable generado en: {exe_file}")
        sys.exit(1)

    print(f"\n✅ Ejecutable generado con éxito: {exe_file}")

    # 2. Copiar carpeta data/ inicial por defecto
    target_data = app_dir / "data"
    target_data.mkdir(exist_ok=True)
    src_settings = root / "data" / "settings.json"
    if src_settings.exists() and not (target_data / "settings.json").exists():
        shutil.copy2(src_settings, target_data / "settings.json")
        print("✅ Configuración inicial copiada a dist/GaleriaDeTiro3D/data/")

    # 3. Empaquetar en archivo ZIP portátil
    zip_output = dist_dir / "GaleriaDeTiro3D_Portable_Win64"
    print("\n📦 Creando archivo ZIP comprimido portátil...")
    shutil.make_archive(str(zip_output), "zip", dist_dir, "GaleriaDeTiro3D")
    print(f"✅ Paquete ZIP listo para distribuir: {zip_output}.zip")

    # 4. Intentar compilar instalador oficial con Inno Setup si está instalado
    iscc = shutil.which("iscc") or r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    if Path(iscc).exists():
        print("\n🛠️ Compilando instalador oficial con Inno Setup...")
        iss_path = root / "installer.iss"
        res_iscc = subprocess.run([str(iscc), str(iss_path)], cwd=root)
        if res_iscc.returncode == 0:
            print("✅ ¡Instalador generado con éxito! -> dist/GaleriaDeTiro3D_Setup.exe")
        else:
            print("⚠️ Inno Setup falló al compilar.")
    else:
        print("\n💡 NOTA SOBRE EL INSTALADOR (.exe de instalación):")
        print("   - Ya tienes el ejecutable listo y funcionando en: dist/GaleriaDeTiro3D/")
        print(f"   - Ya tienes el ZIP portátil listo en: {zip_output}.zip")
        print("   - Para compilar el instalador gráfico clásico (GaleriaDeTiro3D_Setup.exe),")
        print("     instala Inno Setup (https://jrsoftware.org/isdl.php) y dale clic derecho")
        print("     a 'installer.iss' -> 'Compile'.")

    print("\n" + "=" * 60)
    print("🎉 ¡PROCESO DE EMPAQUETADO COMPLETADO EXITOSAMENTE!")
    print("=" * 60)


if __name__ == "__main__":
    main()

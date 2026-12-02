# AstroBlast

Minijuego arcade para Windows: pilota una nave, esquiva asteroides y destrúyelos
para conseguir la máxima puntuación. Hecho con Python + Tkinter y empaquetado en
un único ejecutable.

![Captura de AstroBlast](assets/screenshot.png)

## Descargar

El ejecutable está en la sección
**[Releases](https://github.com/UncosuGitCoder/astroblast/releases/latest)**
de este repositorio. Descarga `AstroBlast.exe` y haz doble clic; no hace falta
instalar Python.

## Cómo jugar

- **← →** o **A / D**: mover la nave
- **ESPACIO** o **clic**: disparar (se puede mantener pulsado)
- **P**: pausa
- **M**: activar/silenciar sonido
- **ENTER**: empezar / reintentar
- **ESC**: pausa, volver al menú

Los asteroides grandes se parten en dos al destruirlos. Recoge estrellas
doradas para sumar 100 puntos y corazones para recuperar una vida. Cada nivel
aumenta la velocidad y la cadencia de enemigos; a partir del nivel 3 la nave
dispara en doble y a partir del 6 en triple.

El récord se guarda en `%APPDATA%\AstroBlast\save.json`.

## Nota sobre Windows SmartScreen

El ejecutable no está firmado digitalmente, así que Windows puede mostrar un
aviso la primera vez. Pulsa **Más información → Ejecutar de todas formas**.
También es posible que algún antivirus marque falsamente los ejecutables
generados con PyInstaller; es un falso positivo habitual.

## Recompilar

Requisitos: Python 3.10 o superior con Tkinter.

Haz doble clic en `build.bat` o ejecuta:

```bat
python -m pip install --upgrade pyinstaller
python tools\make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name AstroBlast --icon "assets\astroblast.ico" --add-data "assets\astroblast.ico;assets" --version-file "version_info.txt" game.py
```

El resultado queda en `dist\AstroBlast.exe`.

Prueba automática del juego (sin abrir ventana):

```bat
python game.py --selftest
```

## Estructura

```
game.py               Juego completo (interfaz, lógica y autotest)
tools/make_icon.py    Generador del icono sin dependencias externas
assets/               Icono .ico, vista previa y captura del juego
version_info.txt      Metadatos del ejecutable de Windows
build.bat             Compilación con un clic
dist/AstroBlast.exe   Aplicación generada (no se sube al repositorio)
```

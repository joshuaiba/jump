#!/bin/sh
# Links `jump` into ~/.local/bin. Installs nothing else and changes no other settings.
set -e
dir=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$HOME/.local/bin"
chmod +x "$dir/jump"
ln -sf "$dir/jump" "$HOME/.local/bin/jump"
"$dir/jump" doctor
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo; echo 'Add this to ~/.zshrc, then open a new terminal:'; echo '  export PATH="$HOME/.local/bin:$PATH"';; esac

# Visual Death OS – Farben für ls, grep, man und Co. (Orange und Blau, wie die Eingabeaufforderung)
[[ $TERM == linux || $TERM == dumb ]] && return   # Textkonsole kann keine Echtfarben

__o='38;2;245;166;35' __b='38;2;90;160;230' __g='38;2;159;211;107' __r='38;2;240;113;106' __v='38;2;180;142;240' __d='38;2;107;112;128'
__hb='38;2;140;190;240' __ar='38;2;214;140;60' __gl='38;2;245;196;100' __h='38;2;220;224;232'

# Ordner blau, ausführbare Dateien orange, Verknüpfungen violett, Kaputtes rot
__ls="rs=0:di=1;$__b:ln=$__v:mh=0:pi=$__gl:so=$__v:do=$__v:bd=$__gl:cd=$__gl:or=1;$__r:mi=1;$__r:su=1;$__r:sg=1;$__r:ca=0:tw=1;$__b:ow=1;$__b:st=1;$__b:ex=1;$__o"
for e in zip tar gz tgz xz zst 7z rar bz2 deb rpm iso img AppImage jar whl; do __ls+=":*.$e=$__ar"; done          # Archive und Pakete: dunkles Orange
for e in png jpg jpeg gif webp svg bmp ico mp3 flac ogg wav mp4 mkv webm avi mov; do __ls+=":*.$e=$__v"; done    # Bilder, Ton und Film: violett
for e in py js ts vue c cc cpp h hpp rs go java cs kt qml html css scss php rb lua; do __ls+=":*.$e=$__hb"; done  # Quelltext: helles Blau
for e in json yml yaml toml ini conf cfg xml sql env service timer desktop; do __ls+=":*.$e=$__g"; done           # Einstellungen und Daten: Grün
for e in md txt pdf odt ods docx xlsx csv rst; do __ls+=":*.$e=$__h"; done                                        # Texte und Dokumente: fast weiß
for e in log bak tmp swp old orig; do __ls+=":*.$e=$__d"; done; __ls+=":*~=$__d"                                  # Logs und Reste: gedämpft
export LS_COLORS="$__ls"

export GREP_COLORS="ms=1;$__o:mc=1;$__o:sl=:cx=:fn=$__b:ln=$__g:bn=$__g:se=$__d"
export GCC_COLORS="error=01;31:warning=01;33:note=$__b:caret=$__o:locus=01:quote=01"

# man und less: Überschriften orange, Optionen blau, Suchtreffer hervorgehoben
export LESS="-R"
export LESS_TERMCAP_md=$'\e[1;38;2;245;166;35m' LESS_TERMCAP_us=$'\e[4;38;2;90;160;230m' LESS_TERMCAP_ue=$'\e[0m' LESS_TERMCAP_me=$'\e[0m'
export LESS_TERMCAP_so=$'\e[1;38;2;20;24;34;48;2;245;166;35m' LESS_TERMCAP_se=$'\e[0m'
export MANROFFOPT="-P -c"

alias diff='diff --color=auto'
alias dmesg='dmesg --color=auto'
alias tree='tree -C'
unset __ls __o __b __g __r __v __d __hb __ar __gl __h e

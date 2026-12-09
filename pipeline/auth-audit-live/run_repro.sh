#!/bin/zsh
# Fresh-context Safari reproduction driver v2. ONLY Safari window id 40345 (agent-created).
# JS passed via env var (system attribute) to avoid AppleScript quoting bugs. Logs redacted in-flight.
WID=40345
cd "$(dirname "$0")"
LOG="hops-redacted.log"
: > "$LOG"

redact() {
  sed -E 's/((code|state|nonce|__clerk_status|__clerk_handshake|session_id|client_id|access_token|refresh_token|id_token|ticket|signature)=)[^&#[:space:]"\\]*/\1REDACTED/g'
}
winurl() { osascript -e "tell application \"Safari\" to get URL of current tab of window id $WID" 2>/dev/null; }
js() { # $1=js $2=guard-substring
  local guard="$2"
  if [ -n "$guard" ]; then
    cur=$(winurl)
    case "$cur" in *"$guard"*) ;; *) echo "GUARD-ABORT expected *$guard* got $cur"; return 9;; esac
  fi
  export JSCODE="$1"
  osascript -e 'tell application "Safari" to do JavaScript (system attribute "JSCODE") in current tab of window id 40345' 2>&1
}
pollurl() { # $1=label $2=secs $3=stop-substring
  local label="$1" secs="$2" pat="$3" end=$(( $(date +%s) + secs ))
  while [ $(date +%s) -lt $end ]; do
    u=$(winurl)
    [ -n "$u" ] && printf '%s [%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$label" "$u" | redact >> "$LOG"
    [ -n "$pat" ] && case "$u" in *"$pat"*) return 0;; esac
    sleep 0.4
  done
  return 1
}

echo "=== start $(date -u +%Y-%m-%dT%H:%M:%SZ) win=$WID ===" | tee -a "$LOG"
osascript -e "tell application \"Safari\" to set URL of current tab of window id $WID to \"https://exams.sidevv.xyz/\"" 2>&1
pollurl "initial-load" 15 "exams.sidevv.xyz"
sleep 4
echo "--- after load url: $(winurl | redact)" | tee -a "$LOG"

INSTALL_JS='(function(){window.__AUDIT={errors:[]};function pushErr(m){try{window.__AUDIT.errors.push(m)}catch(_){} try{var a=JSON.parse(sessionStorage.getItem("__audit_errors")||"[]");a.push({t:new Date().toISOString(),u:location.href,m:String(m).slice(0,500)});sessionStorage.setItem("__audit_errors",JSON.stringify(a.slice(-100)))}catch(_){}} window.addEventListener("error",function(e){pushErr(e.message||String(e))}); window.addEventListener("unhandledrejection",function(e){pushErr("unhandledrejection: "+((e.reason&&e.reason.message||e.reason)))}); var oe=console.error.bind(console); console.error=function(){try{pushErr(Array.prototype.map.call(arguments,function(x){return String((x&&x.message)||x)}).join(" ")).slice(0,500)}catch(_){} oe.apply(null,arguments)}; try{sessionStorage.setItem("__audit_hops","[]");sessionStorage.setItem("__audit_errors","[]")}catch(_){} if(window.__auditTimer)clearInterval(window.__auditTimer); window.__auditTimer=setInterval(function(){try{var h=JSON.parse(sessionStorage.getItem("__audit_hops")||"[]");var c=location.href;if(!h.length||h[h.length-1].u!==c){h.push({t:new Date().toISOString(),u:c});sessionStorage.setItem("__audit_hops",JSON.stringify(h.slice(-300)))}}catch(_){}},200); return "installed";})()'
echo "install-logger: $(js "$INSTALL_JS" "exams.sidevv.xyz")" | tee -a "$LOG"
sleep 2
echo "hops-so-far: $(js 'sessionStorage.getItem("__audit_hops")' "exams.sidevv.xyz" | redact)" | tee -a "$LOG"
GATE_JS='JSON.stringify({href:location.href,title:document.title,gateHidden:document.getElementById("authGate")?document.getElementById("authGate").hidden:null,gateText:(document.getElementById("authGate")||{}).innerText?document.getElementById("authGate").innerText.slice(0,250):"",clerkLoaded:!!window.Clerk,user:!!(window.Clerk&&window.Clerk.user),cookie:(document.cookie||"").slice(0,250),lsKeys:Object.keys(localStorage)})'
echo "gate-before-click: $(js "$GATE_JS" "exams.sidevv.xyz")" | tee -a "$LOG"

# Async baseline /api/me: start fetch, stash result in sessionStorage, read after delay
BASE_JS='(function(){window.__p=null;fetch("/api/me",{credentials:"include"}).then(async function(r){var t=await r.text();window.__p="status="+r.status+" ct="+(r.headers.get("content-type")||"")+" body="+t.slice(0,300)}).catch(function(e){window.__p="fetch-error:"+e.message});return "started"})()'
echo "baseline-start: $(js "$BASE_JS" "exams.sidevv.xyz")" | tee -a "$LOG"
sleep 3
echo "baseline-api-me: $(js 'window.__p||"null-still-pending"' "exams.sidevv.xyz")" | tee -a "$LOG"

echo "click-google: $(js 'var b=document.getElementById("signInGoogle"); if(b){b.click(); "clicked"}else{"no-button gateHidden="+(document.getElementById("authGate")?document.getElementById("authGate").hidden:"nogate")}' "exams.sidevv.xyz")" | tee -a "$LOG"
pollurl "after-click" 25 "accounts.google.com"
echo "after-click url: $(winurl | redact)" | tee -a "$LOG"

CHOOSER_JS='(function(){var t=document.querySelector("[data-identifier=\"siddhantharsoda11@gmail.com\"]");var all=document.querySelectorAll("[data-identifier]");var pw=document.querySelector("input[type=password]");var inp=[].map.call(document.querySelectorAll("input"),function(i){return i.type}).join(",");return JSON.stringify({href:location.href,title:document.title,targetPresent:!!t,allIdentifierCount:all.length,passwordFieldPresent:!!pw,inputTypes:inp.slice(0,200),bodyText:(document.body?document.body.innerText:"").slice(0,700)})})()'
echo "chooser-probe: $(js "$CHOOSER_JS" "accounts.google.com" | redact)" | tee -a "$LOG"

CLICK_JS='(function(){var t=document.querySelector("[data-identifier=\"siddhantharsoda11@gmail.com\"]");if(!t)return "target-absent";t.click();return "clicked-target"})()'
echo "chooser-click: $(js "$CLICK_JS" "accounts.google.com")" | tee -a "$LOG"
pollurl "post-chooser" 35 "exams.sidevv.xyz"
echo "post-chooser url: $(winurl | redact)" | tee -a "$LOG"
sleep 5
pollurl "settle" 3 ""
echo "final url: $(winurl | redact)" | tee -a "$LOG"
echo "=== driver done $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" | tee -a "$LOG"
cat "$LOG"

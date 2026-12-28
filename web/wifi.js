"use strict";
const $=id=>document.getElementById(id);
let last="", sending=false;
async function refresh(){
  try{
    const response=await fetch("/api/wifi",{cache:"no-store"});
    if(!response.ok) throw Error();
    const s=await response.json();
    const wifi=s.transport==="wifi" && s.connected;
    const ready=wifi && s.shown && s.state===4;
    const label=ready?"Wi-Fi 已验证 · 可以拔线":wifi?"Wi-Fi 已连接 · 正在确认画面":s.usb?"USB 已连接 · 请先保持插线":"等待掌机连接";
    $("state").textContent=label;
    document.querySelector("aside").classList.toggle("ok",ready);
    $("msg").textContent=ready?"加密连接正常，掌机已确认画面。信号 "+s.signal+" dBm。请先将电源拨到 ON。":wifi?"正在验证掌机显示，请稍候。":!s.helper?"需要支持 TLS-PSK 的 Python 3.13 或更新版本":s.paused?"已暂停无线，点击「启用无线重连」可恢复。":s.state===-2?"配置写入失败，请重新配对。":s.state===3 && !s.message.includes("未连通")?"已经取得 IP 地址，正在验证与 Mac 的加密连接。":s.message||"首次配网请用 USB 数据线连接，等待掌机上线。";
    $("pair").hidden=wifi;
    $("join").disabled= !s.usb || s.pending || !s.helper || sending;
    $("scan").disabled= !s.usb || s.pending || s.state===3 || sending;
    $("usb").hidden=!s.paired || s.paused;
    $("auto").hidden=!s.paused;
    $("clear").hidden=!s.usb || (!s.paired && !s.state);
    const k=JSON.stringify(s.networks);
    if(last!==k){
      last=k;
      const menu=$("networks");
      menu.replaceChildren(new Option("选择掌机发现的网络…",""));
      for(const name of s.networks) menu.add(new Option(name,name));
      menu.hidden=!s.networks.length;
    }
  } catch {
    $("state").textContent="本机服务未连接";
    $("msg").textContent="请先保持 USB 连接，稍后重试。";
    $("join").disabled=true;
  }
}
async function action(action,data={}){
  if(sending)return;
  sending=true;
  $("err").textContent="";
  $("join").disabled=true;
  try{
    const result=await fetch("/api/wifi",{method:"POST",headers:{"Content-Type":"application/json","X-TickerLight":"1"},body:JSON.stringify({action,...data})});
    if(!result.ok)throw Error((await result.json()).error || "请重新连接后再试");
  }catch(e){$("err").textContent=e.message}
  finally{sending=false;await refresh()}
}
$("networks").onchange=()=>{$("ssid").value=$("networks").value;$("pw").focus()};
$("pair").onsubmit=e=>{
  e.preventDefault();
  action("join",{ssid:$("ssid").value,password:$("pw").value});
  $("pw").value="";
};
for(const id of ["scan","auto","usb","clear"])$(id).onclick=()=>{
  if(id!=="clear"||confirm("清除本机配对信息和掌机保存的网络？之后需要重新通过 USB 配对。"))action(id);
};
refresh();setInterval(refresh,1200);

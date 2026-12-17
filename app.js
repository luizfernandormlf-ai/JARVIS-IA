const form=document.getElementById("composer"),input=document.getElementById("message"),send=document.getElementById("send"),chat=document.getElementById("chat"),welcome=document.getElementById("welcome");
let history=[];
function addMessage(text,role){const el=document.createElement("div");el.className="msg "+role;el.textContent=text;chat.appendChild(el);chat.scrollTop=chat.scrollHeight;return el}
async function submit(text){text=(text||input.value).trim();if(!text||send.disabled)return;if(welcome)welcome.remove();input.value="";history.push({role:"user",content:text});addMessage(text,"user");send.disabled=true;send.textContent="...";const pending=addMessage("Pensando...","assistant");
try{const r=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({messages:history})});const data=await r.json();if(!r.ok)throw new Error(data.error||"Falha ao conversar com o JARVIS.");pending.textContent=data.reply;history.push({role:"assistant",content:data.reply});}catch(e){pending.textContent="Erro: "+e.message;history.pop();}finally{send.disabled=false;send.textContent="ENVIAR ↑";input.focus();chat.scrollTop=chat.scrollHeight}}
form.addEventListener("submit",e=>{e.preventDefault();submit()});
input.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();submit()}});
document.querySelectorAll("[data-prompt]").forEach(b=>b.addEventListener("click",()=>submit(b.dataset.prompt)));

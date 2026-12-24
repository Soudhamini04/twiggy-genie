"use strict";
const $ = (id) => document.getElementById(id);
const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const diets = [["veg","Vegetarian"],["jain","Jain"],["eggetarian","Eggetarian"],["nonveg","Non-vegetarian"]];
let token = sessionStorage.getItem("twiggy_token") || "";
let profile = null, cart = null, busy = false, authMode = "login", pending = false;
let activeOrder = null, trackingTimer = null;
const currency = v => "₹" + Number(v || 0).toLocaleString("en-IN",{maximumFractionDigits:2});
const friendly = s => s.replaceAll("_"," ").replace(/\b\w/g,c=>c.toUpperCase());
const create = (tag,clazz,text) => {const e=document.createElement(tag);if(clazz)e.className=clazz;if(text!==undefined)e.textContent=text;return e;};
function fillSelect(id,items){const select=$(id);for(const item of items){const o=create("option","",Array.isArray(item)?item[1]:item);o.value=Array.isArray(item)?item[0]:item;select.append(o);}}
fillSelect("city",cities);fillSelect("signupCity",cities);fillSelect("diet",diets);fillSelect("signupDiet",diets);
function toast(message){$("toast").textContent=message;$("toast").hidden=false;setTimeout(()=>$("toast").hidden=true,3500);}
function headers(){return token?{"Authorization":"Bearer "+token}:{};}
async function api(path,method="GET",body){
  const res=await fetch(path,{method,headers:{...headers(),...(body!==undefined?{"Content-Type":"application/json"}:{})},body:body===undefined?undefined:JSON.stringify(body)});
  if(res.status===204)return null;
  const data=await res.json().catch(()=>({detail:"Request failed"}));
  if(!res.ok){const d=typeof data.detail==="string"?data.detail:"Check your input and try again.";throw new Error(d);}
  return data;
}
function setAuthMode(mode){
  authMode=mode;$("signupFields").hidden=mode!=="signup";$("loginTab").classList.toggle("selected",mode==="login");$("signupTab").classList.toggle("selected",mode==="signup");
  $("authSubmit").textContent=mode==="login"?"Log in":"Create account";$("signupAddress").required=mode==="signup";$("password").autocomplete=mode==="login"?"current-password":"new-password";
}
$("loginTab").onclick=()=>setAuthMode("login");$("signupTab").onclick=()=>setAuthMode("signup");
function savedProfile(prefix=""){
  const id=key=>prefix?prefix+key[0].toUpperCase()+key.slice(1):key;
  return {city:$(id("city")).value,diet:$(id("diet")).value,address:$(id("address")).value,
          allergens:$(id("allergens")).value.split(",").map(s=>s.trim()).filter(Boolean),budget:Number($(id("budget")).value)};
}
async function authenticate(path,body){
  $("authError").textContent="";
  try{
    const result=await api(path,"POST",body);token=result.token;sessionStorage.setItem("twiggy_token",token);await openWorkspace();
  }catch(e){$("authError").textContent=e.message;}
}
$("authForm").onsubmit=async e=>{e.preventDefault();const body={email:$("email").value,password:$("password").value};if(authMode==="signup")body.profile=savedProfile("signup");$("authSubmit").disabled=true;await authenticate("/api/auth/"+authMode,body);$("authSubmit").disabled=false;};
$("demoButton").onclick=async()=>{$("demoButton").disabled=true;await authenticate("/api/eval/token",{city:"Bengaluru",diet:"veg",allergens:["peanut"],budget:500});$("demoButton").disabled=false;};
function showAuth(){
  token="";sessionStorage.removeItem("twiggy_token");profile=null;cart=null;pending=false;activeOrder=null;clearInterval(trackingTimer);
  $("workspace").hidden=true;$("authView").hidden=false;$("profileButton").hidden=true;$("logoutButton").hidden=true;$("modeBadge").hidden=true;$("tracking").hidden=true;
}
$("logoutButton").onclick=async()=>{try{await api("/api/auth/logout","POST");}catch{}showAuth();};
function renderProfile(){
  const root=$("preferences");root.replaceChildren();
  for(const [k,v] of [["City",profile.city],["Diet",diets.find(x=>x[0]===profile.diet)?.[1]||profile.diet],["Avoid",profile.allergens.length?profile.allergens.join(", "):"None listed"],["Budget",currency(profile.budget)]]){
    const row=create("div","pref-row");row.append(create("span","muted",k),create("strong","",v));root.append(row);
  }
}
async function openWorkspace(){
  try{
    profile=await api("/api/profile");const mode=await api("/api/chat/mode");
    $("modeBadge").textContent=mode.mode==="llm"?"● AI connected":"● Demo mode";$("modeBadge").title=mode.mode==="llm"?(mode.model||"Configured model"):"Rule-based demo; LLM key not configured.";
    $("modeBadge").hidden=false;$("authView").hidden=true;$("workspace").hidden=false;$("profileButton").hidden=false;$("logoutButton").hidden=false;
    renderProfile();$("chatMessages").replaceChildren();
    const welcome=create("div","welcome");welcome.append(create("span","mini-mark","✳"),create("h2","","Hi, I'm Genie."),create("p","","Tell me what you're hungry for. I'll look up real dishes, check your diet and allergies, and ask you before ordering."));
    const quick=create("div","suggestions");for(const txt of ["Order something spicy under ₹300 that arrives in 30 minutes","Suggest a dessert under ₹150"]){const b=create("button","",txt);b.onclick=()=>sendMessage(txt);quick.append(b);}welcome.append(quick);$("chatMessages").append(welcome);renderCart(await api("/api/cart"));setConfirmation(false);
  }catch(e){showAuth();$("authError").textContent="Please sign in again: "+e.message;}
}
function openProfile(){
  if(!profile)return;
  $("city").value=profile.city;$("diet").value=profile.diet;$("address").value=profile.address||"";$("budget").value=profile.budget;$("allergens").value=profile.allergens.join(", ");$("profileError").textContent="";$("profileDialog").showModal();
}
$("profileButton").onclick=openProfile;$("editPrefs").onclick=openProfile;$("closeProfile").onclick=()=>$("profileDialog").close();
$("profileForm").onsubmit=async e=>{e.preventDefault();try{const body=savedProfile();if(body.city===profile.city&&profile.location_source==="provided"){body.lat=profile.lat;body.lng=profile.lng;}profile=await api("/api/profile","PUT",body);renderProfile();renderCart(await api("/api/cart"));setConfirmation(false);$("profileDialog").close();toast(profile.cart_cleared?"Preferences saved; incompatible cart cleared.":"Preferences saved. Review cart again before ordering.");}catch(e){$("profileError").textContent=e.message;}};
function scrollChat(){$("chatMessages").scrollTop=$("chatMessages").scrollHeight;}
function bubble(role,text=""){const b=create("div","bubble "+role,text);$("chatMessages").append(b);scrollChat();return b;}
function renderCart(data){
  cart=data;const root=$("cartBody");root.replaceChildren();
  $("cartCount").textContent=data.items.reduce((sum,i)=>sum+i.quantity,0);$("subtotal").textContent=currency(data.subtotal);$("total").textContent=currency(data.total);$("eta").textContent=data.eta_minutes?data.eta_minutes+" min":"—";
  if(!data.items.length){const empty=create("div","empty-cart");empty.append(create("div","empty-icon","♧"),create("strong","","Your cart is empty"),create("p","","Find food with Genie and it'll appear here."));root.append(empty);}
  else {
    root.append(create("p","small muted",data.restaurant?.name||"Restaurant"));
    for(const item of data.items){const row=create("div","cart-line");const left=create("div");left.append(create("strong","",item.name),create("div","small muted",item.quantity+" × "+currency(item.price)));const tags=create("div","cart-meta");tags.append(create("span","tag",friendly(item.veg_type)),create("span","tag",item.eta_minutes+" min"));left.append(tags);const remove=create("button","button ghost small","Remove");remove.disabled=busy;remove.onclick=()=>sendMessage("Remove "+item.id);left.append(remove);row.append(left,create("strong","",currency(item.line_total)));root.append(row);}
  }
  const warnings=[...data.warnings,...data.violations].map(s=>({default_budget_exceeded:"Above default budget — extra approval required.",high_value_order:"Above ₹2,000 — second approval required.",approximate_delivery_location:"ETA uses approximate city-center location.",explicit_budget_exceeded:"Cart exceeds your requested maximum."}[s]||friendly(s)));
  $("cartWarnings").textContent=warnings.join(" ");$("checkout").disabled=busy||!data.items.length||!!data.violations.length;$("clearCart").disabled=busy||!data.items.length;
}
function setConfirmation(on,data={}){
  pending=on;$("confirmBar").hidden=!on;
  if(on){$("confirmTitle").textContent=data.second?"Confirm again":"Approve your cart?";$("confirmText").textContent=currency(data.total)+(data.second?" · second approval required":" · simulated order");$("approve").textContent=data.second?"Yes, confirm again":"Yes, order";}
}
function renderMatches(restaurants){
  if(!restaurants?.length)return;
  const grid=create("div","match-grid");
  for(const r of restaurants.slice(0,4)){const d=r.dishes[0];if(!d)continue;const card=create("div","match-card");card.append(create("strong","",d.name),create("p","",r.name+" · "+currency(d.price)+" · "+d.eta_minutes+" min"));const button=create("button","button secondary","Add "+d.id);button.onclick=()=>sendMessage("Add "+d.id);card.append(button);grid.append(card);}
  $("chatMessages").append(grid);scrollChat();
}
function renderOrder(order){
  activeOrder=order.order_id;$("tracking").hidden=false;$("orderStatus").textContent=friendly(order.status);
  const statuses=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"];const done=new Set(order.events.map(e=>e.status));const root=$("orderEvents");root.replaceChildren();
  for(const status of (order.status==="CANCELLED"?["PLACED","CANCELLED"]:statuses))root.append(create("li",done.has(status)?"complete":"",friendly(status)));
  $("cancelOrder").disabled=!["PLACED","ACCEPTED"].includes(order.status);
  clearInterval(trackingTimer);if(!["DELIVERED","CANCELLED"].includes(order.status)){trackingTimer=setInterval(async()=>{try{const next=await api("/api/orders/"+activeOrder);if(next.order_id===activeOrder)renderOrder(next);}catch{clearInterval(trackingTimer);}},3500);}
}
$("cancelOrder").onclick=()=>sendMessage("Cancel my order");$("checkout").onclick=()=>sendMessage("Checkout");$("clearCart").onclick=()=>sendMessage("Clear my cart");
$("approve").onclick=()=>sendMessage("Yes");$("decline").onclick=()=>sendMessage("No");
for(const button of document.querySelectorAll("[data-prompt]"))button.onclick=()=>sendMessage(button.dataset.prompt);
async function sendMessage(text){
  text=(text||"").trim();if(!text||busy)return;
  busy=true;$("sendButton").disabled=true;$("approve").disabled=true;$("decline").disabled=true;$("checkout").disabled=true;$("clearCart").disabled=true;$("chatStatus").textContent="Thinking…";$("messageInput").value="";
  setConfirmation(false);bubble("user",text);
  let trace=null,answer=null;const traceRows=new Map();
  function handle(kind,data){
    if(kind==="tool_start"){
      if(!trace){trace=create("div","trace");trace.append(create("div","eyebrow","MCP TOOL ACTIVITY"));$("chatMessages").append(trace);}
      const row=create("div","trace-row");const status=create("span","tool-status","◌");row.append(status,create("span","tool-name",data.name),create("span","muted","Running…"));trace.append(row);traceRows.set(data.name,row);scrollChat();
    }else if(kind==="tool_end"){
      const row=traceRows.get(data.name);if(row){row.children[0].textContent=data.ok?"✓":"!";row.children[0].classList.toggle("failed",!data.ok);row.children[2].textContent=data.summary;}
    }else if(kind==="matches"){renderMatches(data.restaurants);}
    else if(kind==="cart"){renderCart(data);}
    else if(kind==="confirmation"){setConfirmation(data.required,data);}
    else if(kind==="order"){renderOrder(data);}
    else if(kind==="delta"){if(!answer)answer=bubble("assistant");answer.textContent+=data.text;scrollChat();}
    else if(kind==="error"){bubble("system",data.message);}
    else if(kind==="metrics"){$("chatStatus").textContent=data.tool_calls+" tool calls";}
  }
  try{
    const resp=await fetch("/api/chat/stream",{method:"POST",headers:{...headers(),"Content-Type":"application/json"},body:JSON.stringify({message:text})});
    if(!resp.ok||!resp.body)throw new Error("Request failed. Please sign in or try again.");
    const reader=resp.body.getReader(),decoder=new TextDecoder();let buffer="";
    while(true){const {value,done}=await reader.read();if(done)break;buffer+=decoder.decode(value,{stream:true});const chunks=buffer.split("\n\n");buffer=chunks.pop();for(const chunk of chunks){let kind="",data="";for(const line of chunk.split("\n")){if(line.startsWith("event: "))kind=line.slice(7);if(line.startsWith("data: "))data+=line.slice(6);}if(kind&&data)handle(kind,JSON.parse(data));}}
  }catch(e){bubble("system",e.message);setConfirmation(false);}
  finally{busy=false;$("sendButton").disabled=false;$("approve").disabled=false;$("decline").disabled=false;$("chatStatus").textContent="Ready";try{renderCart(await api("/api/cart"));}catch{}$("messageInput").focus();}
}
$("chatForm").onsubmit=e=>{e.preventDefault();sendMessage($("messageInput").value);};
$("messageInput").addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();sendMessage($("messageInput").value);}});
if(token)openWorkspace();

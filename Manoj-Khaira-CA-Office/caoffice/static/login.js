'use strict';
{
const $=id=>document.getElementById(id);
const form=$('f');
let setup=false;

fetch('/api/auth/status').then(r=>r.json()).then(s=>{
  if(s.user){location.replace('/');return}
  if(!s.setupRequired)return;
  setup=true;
  $('title').textContent='Create the first account';
  $('hint').textContent='Choose a username and a password of at least 10 characters.';
  $('again').hidden=false;$('go').textContent='Create account';
  form.elements.password.autocomplete='new-password';
}).catch(()=>{$('err').textContent='Cannot reach the server'});

form.addEventListener('submit',async e=>{
  e.preventDefault();
  const{username,password,repeat}=form.elements,err=$('err');
  err.textContent='';
  if(!username.value.trim()||!password.value){err.textContent='Enter your username and password';return}
  if(setup&&password.value!==repeat.value){err.textContent='Passwords do not match';return}
  $('go').disabled=true;
  try{
    const r=await fetch(setup?'/api/auth/setup':'/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json','X-CAOffice':'1'},
      body:JSON.stringify({username:username.value,password:password.value})});
    if(r.ok){location.replace('/');return}
    err.textContent=(await r.json().catch(()=>({}))).error||'Could not sign in';
  }catch(x){err.textContent='Cannot reach the server'}
  $('go').disabled=false;
});
}

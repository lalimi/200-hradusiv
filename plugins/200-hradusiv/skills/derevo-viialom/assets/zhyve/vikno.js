(function(){
'use strict';
var NS='http://www.w3.org/2000/svg',FAJL=document.body.dataset.fajl==='1',spokii=matchMedia('(prefers-reduced-motion:reduce)');
function Q(s,e){return(e||document).querySelector(s)}
var st=Q('#st'),shK=Q('#klityny'),shZ=Q('#shliuby'),shT=Q('#tsentr'),bik=Q('#bik'),zv=Q('#zvistka'),stsena=Q('#stsena');
var D=null,el={},vyb=0,spys=false,kadrT=[1],vb=null,avto=true,hraie=false,vidkl=null,khov=false,nomerK=0;

/* --- геометрія віяла: та сама, що у viialo.py --- */
function hen(n){return 31-Math.clz32(n)}
function misce(n){var g=hen(n),w=D.span/Math.pow(2,g),a=-D.span/2+(n-Math.pow(2,g))*w;return{g:g,a:a,b:a+w,r0:D.r[g][0],r1:D.r[g][1]}}
function rad(a){return a*Math.PI/180}
function P(r,a){return(r*Math.sin(rad(a))).toFixed(1)+' '+(-r*Math.cos(rad(a))).toFixed(1)}
function sektor(r0,r1,a,b){var d0=3.2/r0*180/Math.PI,d1=3.2/r1*180/Math.PI;return'M'+P(r0,a+d0)+'L'+P(r1,a+d1)+'A'+r1+' '+r1+' 0 0 1 '+P(r1,b-d1)+'L'+P(r0,b-d0)+'A'+r0+' '+r0+' 0 0 0 '+P(r0,a+d0)+'Z'}
function ramka(N){var c=D.r[0][1],x0=-c,x1=c,y0=-c,y1=c;
  N.forEach(function(n){if(n<2)return;var m=misce(n),i,a,r;for(i=0;i<=6;i++)for(r=0;r<2;r++){a=rad(m.a+(m.b-m.a)*i/6);var R=r?m.r1:m.r0,x=R*Math.sin(a),y=-R*Math.cos(a);x0=Math.min(x0,x);x1=Math.max(x1,x);y0=Math.min(y0,y);y1=Math.max(y1,y)}});
  var p=26,w=Math.max(x1-x0+2*p,900),v=Math.max(y1-y0+2*p,560);return[(x0+x1-w)/2,(y0+y1-v)/2,w,v]}

/* --- рух --- */
var plavno=function(t){return 1-Math.pow(1-t,4)};
function rukh(ms,f,kin){if(spokii.matches||document.hidden){f(1);if(kin)kin();return}var s=performance.now();(function k(){var t=Math.min(1,(performance.now()-s)/ms);f(plavno(t));if(t<1)requestAnimationFrame(k);else if(kin)kin()})()}
function pid(r){var k=st.clientWidth/Math.max(1,st.clientHeight),w=r[2],v=r[3];if(w/v<k)w=v*k;else v=w/k;return[r[0]+(r[2]-w)/2,r[1]+(r[3]-v)/2,w,v]}
function stav(r){vb=r;st.setAttribute('viewBox',r.map(function(x){return x.toFixed(1)}).join(' '))}
/* внизу лишається смуга для кнопок і повідомлень, щоб вони не закривали людей */
function zmistom(r){var H=st.clientHeight,k=1-Math.min(72,H*.2)/Math.max(1,H),z=pid([r[0],r[1],r[2],r[3]/k]);return z}
function kadr(N,ms){kadrT=N;if(!D)return;var z=zmistom(ramka(N)),v=vb||z,id=++nomerK;if(!ms||!vb)return stav(z);rukh(ms,function(t){if(id===nomerK)stav(v.map(function(x,i){return x+(z[i]-x)*t}))})}
function usi(){return Object.keys(el).map(Number).concat(1)}

/* --- клітинки --- */
function zroby(s){var g=document.createElementNS(NS,'g');g.innerHTML=s;return g.firstChild}
function pidpys(n,g){var p=D.liudy[n];g.setAttribute('tabindex','0');g.setAttribute('role','button');g.setAttribute('aria-label',(p.rid?p.rid+': ':'')+p.imia);var t=Q('title',g);if(t)t.remove()}
function vmisty(g){g.querySelectorAll('text[data-w]').forEach(function(t){var w=+t.dataset.w,l=t.getComputedTextLength(),f=+t.getAttribute('font-size');if(l>w)t.setAttribute('font-size',Math.max(9,f*w/l-.2).toFixed(1))})}
function stavy(n){var g=zroby(D.klityny[n]);pidpys(n,g);if(el[n])el[n].replaceWith(g);else shK.insertBefore(g,Array.prototype.find.call(shK.children,function(x){return+x.dataset.n>n})||null);el[n]=g;vmisty(g);return g}
function teksty(g,o){g.querySelectorAll('text').forEach(function(t){t.style.opacity=o>=1?'':o})}
function rozhorny(n,ms){var g=stavy(n),m=misce(n),c=(m.a+m.b)/2,F=g.querySelectorAll('.bg,.fr');
  rukh(ms||760,function(t){var k=.25+.75*t,d=sektor(m.r0,m.r0+4+(m.r1-m.r0-4)*t,c-(c-m.a)*k,c+(m.b-c)*k);F.forEach(function(p){p.setAttribute('d',d)});if(!g.classList.contains('none'))teksty(g,Math.max(0,t*2.4-1.4))},function(){if(el[n]===g)obrane()})}
function nalyi(n){var g=el[n],m=misce(n),p=document.createElementNS(NS,'path');p.setAttribute('class','lyi');Q('.fr',g).after(p);g.classList.add('llie');
  rukh(950,function(t){p.setAttribute('d',sektor(m.r0,m.r0+2+(m.r1-m.r0-2)*t,m.a,m.b))},function(){if(el[n]===g){stavy(n);obrane()}})}
function zhorny(n){var g=el[n];delete el[n];rukh(300,function(t){g.style.opacity=1-t},function(){g.remove()})}
function kiltsia(z){shZ.textContent='';if(!z)return;Object.keys(D.shliuby).forEach(function(n){shZ.append(zroby(D.shliuby[n]))})}
function tsentr(){shT.innerHTML=D.tsentr;vmisty(shT);shT.setAttribute('aria-label',D.liudy[1].imia)}
function zvistka(t){zv.textContent=t;zv.classList.add('ie');clearTimeout(zvistka.t);zvistka.t=setTimeout(function(){zv.classList.remove('ie')},5200)}

/* --- нові дані --- */
function pryimy(N,persh){
  if(hraie){vidkl=N;return}
  var S=D;D=N;Q('#nazva').textContent=D.nazva;document.title=D.nazva;
  Q('#pidsumok').textContent=D.pidpys||(D.liudei<2?'Поки що одна людина':'Людей у дереві: '+D.liudei+'. '+(D.dovedeno?'Доведено документом: '+D.dovedeno+'.':'Документів ще немає.'));
  Q('#kshl').hidden=!Object.keys(D.shliuby).length;Q('#pusto').hidden=D.liudei>1;Q('#hraty').disabled=D.liudei<3||spokii.matches;
  tsentr();
  var nov=[],dov=[],K=Object.keys(D.klityny).map(Number).sort(function(a,b){return a-b});
  Object.keys(el).forEach(function(n){if(!D.klityny[n])zhorny(+n)});
  K.forEach(function(n){var a=S&&S.klityny[n],p=S&&S.liudy[n],q=D.liudy[n];if(!el[n]||!a)nov.push(n);else if(a!==D.klityny[n]){if(p.st==='none')nov.push(n);else if(q.st==='document'&&p.st!=='document')dov.push(n);else stavy(n)}});
  if(vyb&&!D.liudy[vyb])vyb=0;
  if(avto)kadr(K.concat(1),persh?0:800);
  var krok=persh?Math.min(90,1400/Math.max(1,nov.length)):130;
  nov.forEach(function(n,i){if(el[n]&&D.liudy[n].st!=='none'){el[n].remove();delete el[n]}if(spokii.matches)return rozhorny(n);setTimeout(function(){if(D.klityny[n])rozhorny(n)},i*krok)});
  dov.forEach(function(n){pidpys(n,el[n]);nalyi(n)});
  setTimeout(function(){if(!hraie)kiltsia(true)},spokii.matches?0:nov.length*krok+(nov.length?500:0));
  if(!persh){var liud=nov.filter(function(n){return/oral|document/.test(D.liudy[n].st)&&!D.liudy[n].skh});
    if(dov.length)zvistka('Знайдено документ: '+D.liudy[dov[0]].rid+', '+D.liudy[dov[0]].imia+(dov.length>1?' і ще '+(dov.length-1):''));
    else if(liud.length)zvistka('Нове в дереві: '+D.liudy[liud[0]].rid+', '+D.liudy[liud[0]].imia+(liud.length>1?' і ще '+(liud.length-1):''))}
  panel();obrane()}

/* --- вибір --- */
function obrane(){st.classList.toggle('obrano',!!vyb);var L={};for(var n=vyb;n;n>>=1)L[n]=1;
  usi().forEach(function(n){var g=n===1?shT:el[n];g.classList.toggle('liniia',!!L[n]);g.classList.toggle('obrano',n===vyb)})}
function vuzko(){return getComputedStyle(Q('footer')).display==='none'}
function vyber(n){vyb=n;spys=false;panel();obrane();if(vuzko()){avto=true;kadr(n>1?[n,n^1].filter(function(q){return el[q]}):usi(),500)}}
function E(t,k,s){var e=document.createElement(t);if(k)e.className=k;if(s!=null)e.textContent=s;return e}
function pered(e,m){m.forEach(function(x){if(x)e.append(x)});return e}
function panel(){
  var pok=vyb||spys||vuzko();bik.hidden=!pok;Q('#spysok').setAttribute('aria-expanded',!!spys&&!vyb);if(!pok)return;
  var bulo=bik.dataset.n===String(vyb)?bik.scrollTop:0;bik.dataset.n=vyb;bik.textContent='';bik.append(vyb?kartka(vyb):usiLiudy());bik.scrollTop=bulo}
function zakryi(t){var b=E('button','zakryty',t);b.type='button';b.onclick=function(){var n=vyb;vyb=0;spys=false;panel();obrane();if(vuzko()&&avto)kadr(usi(),500);var g=n===1?shT:el[n];if(g)g.focus({preventScroll:true})};return b}
var ST={document:['Названо в документі',''],oral:['Відомо зі слів родини','Документ, який називає батьків, зробить клітинку суцільною.'],patronymic:['Ім\'я видно лише з по батькові','Прізвище й решту ще треба знайти.']};
function dok(d){var li=E('li'),n=d.url?E('a','',d.nazva):E('span','',d.nazva);if(d.url){n.href=d.url;n.target='_blank';n.rel='noopener noreferrer'}li.append(n);var s=[d.vyd,d.data,d.shyfr].filter(Boolean).join(', ');if(s)li.append(E('small','',s));
  if(d.foto){var a=E('a');a.href='/foto/'+d.foto;a.target='_blank';a.rel='noopener';if(d.pdf)a.textContent='Відкрити PDF';else{var i=E('img');i.src=a.href;i.alt='Фото: '+d.nazva;a.append(i)}li.append(a)}return li}
function rozdil(t,L,f){if(!L||!L.length)return null;var x=document.createDocumentFragment(),u=E('ul','docs');L.forEach(function(v){u.append(f(v))});x.append(E('h3','',t),u);return x}
function kartka(n){
  var p=D.liudy[n],f=E('div',p.kol),v=E('div','verkh'),st0=ST[p.st];
  pered(v,[E('p','rid',n===1?'Звідси росте дерево':p.rid),zakryi(vuzko()?'Усі люди':'Закрити')]);pered(f,[v,E('h2','',p.imia)]);
  var fk=[p.nar&&(/^\d{4}$/.test(p.nar)?p.nar+' р. н.':'Народження: '+p.nar),p.pom&&'пом. '+p.pom,p.mistse,p.vira,p.sprava].filter(Boolean).concat(p.notes||[]);if(fk.length)f.append(E('p','fakty',fk.join(', ')));
  if(st0){var d=E('p','dokaz '+p.st),t=E('span');t.append(E('b','',st0[0]),document.createTextNode(p.chomu&&p.chomu!=='Названо в документі'&&p.chomu!=='Зі слів родини'?p.chomu:st0[1]));d.append(E('i','sw'+(p.st==='oral'?' x':p.st==='patronymic'?' y':'')),t);f.append(d)}else if(p.chomu)f.append(E('p','fakty',p.chomu));
  if(p.shliub)pered(f,[E('h3','','Шлюб названо в документі'),E('p','',p.shliub)]);
  pered(f,[rozdil('На чому тримається зв\'язок',p.docs,dok),rozdil('Ще документи про цю людину',p.inshi,dok),rozdil('Брати й сестри',p.braty,function(x){return E('li','',x)}),rozdil('Чого бракує',p.treba,function(x){return E('li','',x)})]);
  if(p.zapyt){var z=E('div','zapyt'),q=E('p','',p.zapyt),b=E('button','','Скопіювати запит для Claude');b.type='button';b.onclick=function(){kopiia(p.zapyt,q,b)};pered(z,[q,b]);f.append(z)}
  return f}
function kopiia(t,q,b){function ok(){b.textContent='Скопійовано';setTimeout(function(){b.textContent='Скопіювати запит для Claude'},1800)}
  function star(){var r=document.createRange();r.selectNodeContents(q);var s=getSelection();s.removeAllRanges();s.addRange(r);try{document.execCommand('copy')&&ok()}catch(e){}}
  if(navigator.clipboard&&isSecureContext)navigator.clipboard.writeText(t).then(ok,star);else star()}
var RODY=[['r','Батьки'],['a','Рід дідуся по татові'],['b','Рід бабусі по татові'],['c','Рід дідуся по мамі'],['d','Рід бабусі по мамі']];
function usiLiudy(){var f=E('div','rody'),v=E('div','verkh');pered(v,[E('h2','','Усі люди'),vuzko()?null:zakryi('Закрити')]);f.append(v);
  RODY.forEach(function(r){var L=D.cherha.filter(function(n){return n>1&&D.liudy[n].kol===r[0]}).sort(function(a,b){return a-b});if(!L.length)return;var s=E('section',r[0]);s.append(E('h3','',r[1]));
    L.forEach(function(n){var p=D.liudy[n],b=E('button',p.st);b.type='button';pered(b,[E('span','',p.imia),E('small','',[p.rid,p.nar,p.mistse].filter(Boolean).join(', '))]);b.onclick=function(){vyber(n)};s.append(b)});f.append(s)});
  if(D.uvaha.length){var u=E('ul','uvaha');D.uvaha.forEach(function(t){u.append(E('li','',t))});pered(f,[E('h3','','Зверніть увагу'),u])}
  return f}

/* --- як росло дерево --- */
function hraty(){if(hraie||!D||D.liudei<3)return;hraie=true;vyb=0;spys=false;panel();obrane();avto=true;Q('#hraty').disabled=true;
  Object.keys(el).forEach(function(n){el[n].remove()});el={};kiltsia(false);var L=D.cherha.filter(function(n){return n>1}),vydno=[1],i=0,k=Math.max(190,Math.min(620,9000/L.length));kadr([1],400);
  (function krok(){if(i<L.length){var n=L[i++];vydno.push(n);kadr(vydno.slice(),k*1.6);rozhorny(n,Math.max(420,k*1.3));setTimeout(krok,k);return}
    setTimeout(function(){var K=Object.keys(D.klityny).map(Number);K.forEach(function(n){if(!el[n])rozhorny(n,500)});kadr(K.concat(1),700);kiltsia(true);hraie=false;Q('#hraty').disabled=false;panel();if(vidkl){var v=vidkl;vidkl=null;pryimy(v)}},k+350)})()}

/* --- миша, пальці, клавіатура --- */
function maisht(k,x,y){avto=false;nomerK++;var r=st.getBoundingClientRect(),px=(x-r.left)/r.width,py=(y-r.top)/r.height,w=Math.min(6000,Math.max(240,vb[2]*k)),v=vb[3]*w/vb[2];stav([vb[0]+px*(vb[2]-w),vb[1]+py*(vb[3]-v),w,v])}
st.addEventListener('wheel',function(e){e.preventDefault();maisht(Math.exp((e.ctrlKey?.01:.0016)*e.deltaY*(e.deltaMode?18:1)),e.clientX,e.clientY)},{passive:false});
var pal={},rushyv=false,vidst=0;
st.addEventListener('pointerdown',function(e){if(e.button)return;pal[e.pointerId]=[e.clientX,e.clientY];if(Object.keys(pal).length===1)rushyv=false;vidst=0});
addEventListener('pointermove',function(e){var p=pal[e.pointerId];if(!p||!vb)return;var I=Object.keys(pal),dx=e.clientX-p[0],dy=e.clientY-p[1];
  if(I.length>1){pal[e.pointerId]=[e.clientX,e.clientY];rushyv=true;var a=pal[I[0]],b=pal[I[1]],d=Math.hypot(a[0]-b[0],a[1]-b[1]);if(vidst&&d)maisht(vidst/d,(a[0]+b[0])/2,(a[1]+b[1])/2);vidst=d;return}
  if(!rushyv&&Math.hypot(dx,dy)<6)return;rushyv=true;avto=false;nomerK++;st.classList.add('tiahne');pal[e.pointerId]=[e.clientX,e.clientY];var k=vb[2]/st.clientWidth;stav([vb[0]-dx*k,vb[1]-dy*k,vb[2],vb[3]])});
function pusty(e){delete pal[e.pointerId];vidst=0;st.classList.remove('tiahne')}addEventListener('pointerup',pusty);addEventListener('pointercancel',pusty);
st.addEventListener('click',function(e){if(rushyv||hraie)return;var g=e.target.closest('[data-n]');if(g)vyber(+g.dataset.n);else if(vyb){vyb=0;panel();obrane();if(vuzko())kadr(usi(),500)}});
st.addEventListener('keydown',function(e){var g=e.target.closest('[data-n]');if(!g)return;var n=+g.dataset.n,c={ArrowUp:el[2*n]?2*n:2*n+1,ArrowDown:n>>1,ArrowLeft:n-1,ArrowRight:n+1}[e.key];
  if(e.key==='Enter'||e.key===' '){e.preventDefault();vyber(n)}else if(c!==undefined){e.preventDefault();if((e.key==='ArrowLeft'||e.key==='ArrowRight')&&hen(c)!==hen(n))return;var q=c===1?shT:el[c];if(q)q.focus({preventScroll:true})}});
addEventListener('keydown',function(e){if(e.key!=='Escape')return;if(!Q('#menu').hidden)return menu(false);var b=Q('.zakryty');if(b)b.click()});

/* --- кнопки --- */
function menu(v){Q('#menu').hidden=!v;Q('#shche').setAttribute('aria-expanded',v)}
Q('#shche').onclick=function(){menu(Q('#menu').hidden)};addEventListener('click',function(e){if(!e.target.closest('.shche'))menu(false)});
Q('#hraty').onclick=hraty;Q('#spysok').onclick=function(){spys=vyb?true:!spys;vyb=0;panel();obrane()};
Q('#use').onclick=function(){avto=true;kadr(usi(),500)};
function knopka(k){var r=st.getBoundingClientRect();maisht(k,r.left+r.width/2,r.top+r.height/2)}Q('#blyzhche').onclick=function(){knopka(.72)};Q('#dali').onclick=function(){knopka(1.39)};
function zavantazh(b,n){var a=E('a');a.href=typeof b==='string'?b:URL.createObjectURL(b);a.download=n;document.body.append(a);a.click();a.remove()}
Q('#kartynka').onclick=function(){menu(false);if(hraie)return;
  var r=ramka(usi()),v=120,niz=70,w=r[2],h=r[3]+v+niz,c=getComputedStyle(document.documentElement),z=['bg','card','ink','mut','rule','a','b','c','d','r'].map(function(k){return'--'+k+':'+c.getPropertyValue('--'+k)}).join(';');
  var kl=shK.cloneNode(true);kl.querySelectorAll('.none text').forEach(function(t){t.remove()});kl.querySelectorAll('.lyi').forEach(function(t){t.remove()});
  var e=E('div');e.textContent=D.nazva;var naz=e.innerHTML,y=r[1]+r[3]+44,x=r[0]+30,leh=[['','названо в документі',290],['stroke-dasharray:9 6;fill-opacity:0','зі слів родини',230],['stroke-dasharray:2 6;fill-opacity:0','видно лише з по батькові',0]].map(function(q){var s='<rect x="'+x+'" y="'+(y-17)+'" width="34" height="22" rx="4" style="fill:'+c.getPropertyValue('--mut')+';stroke:'+c.getPropertyValue('--mut')+';stroke-width:2.4;'+q[0]+'"/><text x="'+(x+46)+'" y="'+y+'" font-size="21" style="fill:'+c.getPropertyValue('--mut')+'">'+q[1]+'</text>';x+=q[2];return s}).join('');
  var svg='<svg xmlns="'+NS+'" width="'+w+'" height="'+h+'" viewBox="'+[r[0],r[1]-v,w,h].join(' ')+'" style="'+z+';font-family:Golos,system-ui,sans-serif"><style>'+Q('#shryft').textContent+Q('#kolory').textContent.replace(/:root\{[^}]*\}|@media[^{]*\{\s*\}/g,'')+'</style><rect x="'+r[0]+'" y="'+(r[1]-v)+'" width="'+w+'" height="'+h+'" fill="'+c.getPropertyValue('--bg')+'"/><text x="'+(r[0]+30)+'" y="'+(r[1]-v+76)+'" font-size="54" font-weight="850" style="fill:'+c.getPropertyValue('--ink')+'">'+naz+'</text>'+new XMLSerializer().serializeToString(kl)+new XMLSerializer().serializeToString(shZ)+shT.innerHTML+leh+'</svg>';
  var im=new Image();im.onload=function(){(im.decode?im.decode().catch(function(){}):Promise.resolve()).then(function(){return new Promise(function(k){setTimeout(k,150)})}).then(function(){var k=Math.min(3,3600/w),cv=E('canvas');cv.width=w*k;cv.height=h*k;cv.getContext('2d').drawImage(im,0,0,cv.width,cv.height);cv.toBlob(function(b){zavantazh(b,'derevo.png');zvistka('Картинку збережено: derevo.png')},'image/png')})};
  im.onerror=function(){zvistka('Картинку зберегти не вийшло')};im.src=URL.createObjectURL(new Blob([svg],{type:'image/svg+xml'}))};
Q('#fajl').onclick=function(){menu(false);zavantazh('/fajl?zhyvi='+(khov?0:1),'derevo.html');zvistka(khov||!D.zhyvykh?'Файл збережено':'Файл збережено. У ньому є живі люди: показуйте лише рідним')};
Q('#khovaty').onclick=function(){khov=!khov;this.setAttribute('aria-checked',khov);vyb=0;zv.textContent='';zv.classList.remove('ie');beru()};

/* --- зв'язок --- */
var zvq=Q('#zviazok');function stan(t,ok){zvq.textContent=t;zvq.classList.toggle('zhyvyi',!!ok)}
function beru(){return fetch('/dani?zhyvi='+(khov?0:1)).then(function(r){return r.ok?r.json():r.text().then(function(t){throw Error(t)})}).then(function(N){stan(N.pomylka?'Реєстр не читається: '+N.pomylka:'Оновлюється само',!N.pomylka);var persh=!D;if(!persh&&JSON.stringify(N)===JSON.stringify(D))return;pryimy(N,persh)}).catch(function(e){stan(String(e.message||e))})}
new ResizeObserver(function(){if(!D||!vb)return;if(avto)kadr(kadrT,0);else stav(pid(vb))}).observe(stsena);
matchMedia('(max-width:760px),(max-aspect-ratio:1/1)').addEventListener('change',function(){if(D){panel();avto=true;kadr(usi(),0)}});
(document.fonts&&document.fonts.ready?Promise.all([document.fonts.load('700 20px Golos','Аa'),document.fonts.ready]).catch(function(){}):Promise.resolve()).then(function(){
  if(FAJL){Q('#khovaty').hidden=Q('#fajl').hidden=true;pryimy(JSON.parse(Q('#dani').textContent),true);return}
  var s=new EventSource('/podii');s.onmessage=beru;s.onerror=function(){stan('Вікно від\'єдналося від Claude. На екрані останній стан.')}});
})();

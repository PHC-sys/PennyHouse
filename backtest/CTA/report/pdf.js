// node pdf.js 입력.html 출력.pdf 가로px 세로px
const {chromium}=require('playwright');(async()=>{const [,,i,o,w,h]=process.argv;const b=await chromium.launch();const p=await b.newPage();
await p.goto('file://'+i);await p.evaluate(()=>document.fonts.ready);await p.pdf({path:o,width:w+'px',height:h+'px',printBackground:true,preferCSSPageSize:true});
const bad=await p.evaluate(()=>[...document.querySelectorAll('section')].map((s,i)=>{const lim=s.getBoundingClientRect().bottom,ft=s.querySelector('footer,.nt:last-child');const ab=ft&&getComputedStyle(ft).position==='absolute'?ft.getBoundingClientRect().top:lim;const m=Math.max(...[...s.children].filter(e=>e!==ft&&getComputedStyle(e).position!=='absolute').map(e=>e.getBoundingClientRect().bottom));return m>ab||s.scrollWidth>s.clientWidth?[i,Math.round(m-ab),s.scrollWidth-s.clientWidth]:0}).filter(Boolean));
console.log(o,'넘침',JSON.stringify(bad));await b.close()})()

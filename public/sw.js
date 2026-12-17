'use strict';
const CACHE='tr-student-public-r38-guest1';
const HASHES={"index.html":"4eca545f69da6e65d7f7ef879d8890ff2170dfb85b3e7a2eacd1bbd2898931c1","manifest.webmanifest":"4fb9fcdd5bb36fa416d4715797597392e63a71ebb401a55e4d33186923bcf9db","install.js":"e1126853510e9a08d09b21f29431664a8ca9669ae769194d76f0be0b8442efd6","icon-192.png":"40ac966d4e734cb1c6183292b9f8f44395347599f3b72a6c5c21be2a544227e0","icon-512.png":"aa6a44fcb36e2b3729f019e6e42c8336b3067fa5bfc8cda1b6db6c6a00f84696","recovery.js":"522ccb026f1567da424696c9b38cd69bd7185a0f2dadbb96a5be91a5bbe87f36"};
const ASSETS=Object.keys(HASHES);
const hash=async r=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await r.clone().arrayBuffer())),x=>x.toString(16).padStart(2,'0')).join('');
const absolute=p=>new URL(p,self.registration.scope).href;
const SHELL=absolute('index.html');const allowed=new Set(ASSETS.map(absolute));
// One complete version is cached before installation is considered successful.
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const cache=await caches.open(CACHE);
 try{for(const url of allowed){const response=await fetch(new Request(url,{cache:'reload',credentials:'omit',redirect:'error'}));if(!response.ok||response.type==='opaque'||response.url!==url)throw Error('Unusable public asset');if(url===SHELL&&!(response.headers.get('content-type')||'').includes('text/html'))throw Error('Invalid shell');const name=ASSETS.find(n=>absolute(n)===url);if(await hash(response)!==HASHES[name])throw Error('Asset integrity mismatch');await cache.put(url,response)}}catch(error){await caches.delete(CACHE);throw error}
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{for(const k of await caches.keys())if(k.startsWith('tr-student-public-r')&&k!==CACHE)await caches.delete(k);await self.clients.claim()})()));
self.addEventListener('message',event=>{if(event.data?.type==='TR_ACTIVATE_UPDATE')self.skipWaiting()});
self.addEventListener('fetch',event=>{
 const req=event.request;if(req.method!=='GET'||req.headers.has('Authorization'))return;
 const url=new URL(req.url),scope=new URL(self.registration.scope);if(url.origin!==scope.origin)return;
 const nav=req.mode==='navigate'&&(url.pathname===scope.pathname||url.pathname===new URL(SHELL).pathname);
 if(!nav&&!allowed.has(url.href))return;
 event.respondWith((async()=>{const cache=await caches.open(CACHE);return await cache.match(nav?SHELL:url.href)||fetch(req)})());
});

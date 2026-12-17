'use strict';
const CACHE='tr-student-public-r47-guest1';
const HASHES={"index.html":"56cdbc02558b8834b5d52881c8dc44be7b4be3eab57546cce243dff659e8cc8b","manifest.webmanifest":"4fb9fcdd5bb36fa416d4715797597392e63a71ebb401a55e4d33186923bcf9db","install.js":"88420dcc8dfb298452ff215207ed9955ff5d83fb6bff634e6af19f7807446eac","icon-192.png":"40ac966d4e734cb1c6183292b9f8f44395347599f3b72a6c5c21be2a544227e0","icon-512.png":"aa6a44fcb36e2b3729f019e6e42c8336b3067fa5bfc8cda1b6db6c6a00f84696","recovery.js":"5d904c269c2b59defad3f5f5498df7ebc77b003cf7544dc9fbe2cc5fe111623e","favicon.ico":"374e11b60115fceb37e8340309f3c5cd43467b6a2aaff03271a22306d1b77e5e","favicon.svg":"296a5bb8d99375158028d0b0ca76127b4c1762e0fab74da6c2c7b129262269fb"};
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

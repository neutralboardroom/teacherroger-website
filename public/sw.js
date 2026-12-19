const allowed=new Set(['/', '/learn/', '/suansriwittaya/', '/go/', '/brand/sweep-horizontal.svg','/favicon.svg','/favicon.ico','/brand/favicon-180.png','/brand/favicon-192.png','/brand/favicon-512.png','/manifest.webmanifest'])
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()))
self.addEventListener('fetch',e=>{
 const u=new URL(e.request.url)
 if(e.request.method!=='GET'||u.origin!==location.origin||!allowed.has(u.pathname)||e.request.headers.has('Authorization'))return
 e.respondWith(fetch(e.request).then(r=>{if(r.status>=500)throw Error();return r}).catch(async()=>{
  const name='teacherroger-student-R54'
  if(await caches.has(name)){
   const c=await caches.open(name)
   if(await c.match('/offline.json'))return await c.match(u.pathname)||Response.error()
  }
  return Response.error()
 }))
})

document.getElementById('show-map')?.addEventListener('click',e=>{
const mapEl=document.getElementById('pharmacy-map');mapEl.hidden=false;
if(!window.L)return;
if(mapEl.dataset.loaded)return;
mapEl.dataset.loaded='1';
const points=JSON.parse(document.getElementById('pharmacy-map-points').textContent),m=L.map(mapEl);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{attribution:'&copy; OpenStreetMap contributors',maxZoom:19}).addTo(m);
const bounds=[];
points.forEach(p=>{bounds.push([p.lat,p.lon]);const link=document.createElement('a');link.textContent=p.name;link.href=p.url;L.marker([p.lat,p.lon]).addTo(m).bindPopup(link)});
m.fitBounds(bounds,{padding:[25,25],maxZoom:15});e.target.textContent='Pharmacy map';
});

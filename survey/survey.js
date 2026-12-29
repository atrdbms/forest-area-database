/* Village survey maps (survey numbers) as a map layer, used by the Forest Area Management map, the Encroachment map and the RoFR map.
   Data: survey.json beside this file, made by encroachment/pipeline/survey.py. It is loaded when the layer is first switched on.
     villages: [name, mandal, outline]   parcels: [village, survey no ('' = not valid), note, ha, ha inside forest compartments, forest-size, [x,y], polygons]
   Village outlines at every zoom, parcels from zoom 13, survey numbers from zoom 16.
   The layer takes no taps itself, so everything under and over it still opens. A tap on open ground opens the parcel;
   any other box opened on the map (compartment, RoFR title, field) gets one more line with the survey number of that place. */
(function(){
  const SRC=document.currentScript.src.replace(/[^/]*$/,'')+'survey.json';
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const css=document.createElement('style');
  css.textContent='.atr-sv span{display:inline-block;transform:translate(-50%,-50%);white-space:nowrap;color:#fff;text-shadow:0 0 3px #000,0 0 3px #000,0 0 2px #000;font:700 12px/1 system-ui,sans-serif}.atr-sv.no span{color:#ffb3ad;font-weight:600;font-size:11px}.atr-sv.vil span{font-size:13px;color:#fff3c4}'+
    '.atr-sv-line{margin-top:6px;padding-top:6px;border-top:1px solid #ccc}.atr-sv-msg{background:#fff;color:#14201a;padding:5px 10px;border-radius:6px;font:600 13px/1.35 system-ui,sans-serif;box-shadow:0 1px 5px #0006;max-width:240px}';
  document.head.appendChild(css);
  const ring=f=>{const o=[];let x=0,y=0;for(let i=0;i<f.length;i+=2){x+=f[i];y+=f[i+1];o.push([y/1e5,x/1e5])}return o};
  const hit=(la,ln,r)=>{let c=false;for(let i=0,j=r.length-1;i<r.length;j=i++){const a=r[i],b=r[j];if((a[0]>la)!==(b[0]>la)&&ln<(b[1]-a[1])*(la-a[0])/(b[0]-a[0])+a[1])c=!c}return c};
  let data=null;
  function load(){
    return data=data||fetch(SRC).then(r=>{if(!r.ok)throw 0;return r.json()}).then(j=>({
      villages:j.villages.map(v=>({name:v[0],mandal:v[1],ll:v[2].map(p=>p.map(ring))})),
      parcels:j.parcels.map(p=>{const ll=p[7].map(q=>q.map(ring));let s=90,w=180,n=-90,e=-180;
        for(const q of ll)for(const c of q[0]){if(c[0]<s)s=c[0];if(c[0]>n)n=c[0];if(c[1]<w)w=c[1];if(c[1]>e)e=c[1]}
        return {v:p[0],no:p[1],note:p[2],ha:p[3],forest:p[4],big:p[5],at:[p[6][1]/1e5,p[6][0]/1e5],ll,s,w,n,e}})})).catch(x=>{data=null;throw x});
  }
  const STYLE={ok:{color:'#fff',weight:1.1,fill:false},big:{color:'#ffb000',weight:2,fillColor:'#ffb000',fillOpacity:.1},no:{color:'#ff5a4f',weight:1.2,dashArray:'4 4',fillColor:'#ff5a4f',fillOpacity:.14}};
  const Msg=L.Control.extend({options:{position:'bottomleft'},onAdd(){return this.el=L.DomUtil.create('div','atr-sv-msg')}});
  window.atrSurveyLayer=()=>new (L.Layer.extend({
    onAdd(map){
      if(!map.getPane('atrSurvey')){for(const [n,z] of [['atrSurvey',440],['atrSurveyNames',610]]){const p=map.createPane(n);p.style.zIndex=z;p.style.pointerEvents='none'}}
      this._r=this._r||L.canvas({pane:'atrSurvey',padding:.2});
      this._g=L.layerGroup().addTo(map);this._msg=new Msg().addTo(map);this._say('Loading village survey maps…');
      map.on('moveend',this._draw,this).on('click',this._tap,this).on('popupopen',this._more,this);
      load().then(d=>{this._d=d;if(this._map)this._draw()}).catch(()=>this._say('The village survey maps could not be loaded. Switch the layer off and on to try again.'));
    },
    onRemove(map){map.off('moveend',this._draw,this).off('click',this._tap,this).off('popupopen',this._more,this);this._g.remove();this._msg.remove();this._r.remove();},
    _say(t){const e=this._msg&&this._msg.el;if(e){e.textContent=t;e.style.display=t?'':'none'}},
    _draw(){
      const map=this._map,d=this._d;if(!map||!d)return;
      const z=map.getZoom(),b=map.getBounds().pad(.15),S=b.getSouth(),N=b.getNorth(),W=b.getWest(),E=b.getEast(),g=this._g;
      const name=(at,t,c)=>g.addLayer(L.marker(at,{pane:'atrSurveyNames',interactive:false,keyboard:false,icon:L.divIcon({className:'atr-sv '+c,html:`<span>${esc(t)}</span>`,iconSize:[0,0]})}));
      g.clearLayers();
      if(z>=13)for(const p of d.parcels){if(p.n<S||p.s>N||p.e<W||p.w>E)continue;
        g.addLayer(L.polygon(p.ll,{...STYLE[p.no?p.big?'big':'ok':'no'],renderer:this._r,pane:'atrSurvey',interactive:false}));
        if(z>=16||p.big&&z>=14)name(p.at,p.no||p.note||'No number',p.no?'':'no')}
      for(const v of d.villages){const l=L.polygon(v.ll,{color:'#fff3c4',weight:z>=13?3:1.6,fill:false,renderer:this._r,pane:'atrSurvey',interactive:false});
        if(!l.getBounds().intersects(b))continue;g.addLayer(l);if(z>=11&&z<16)name(l.getBounds().getCenter(),v.name,'vil')}
      this._say(z<13?'Zoom in to see the survey numbers.':'');
    },
    find(ll){const la=ll.lat,ln=ll.lng;return (this._d?this._d.parcels:[]).filter(p=>la>=p.s&&la<=p.n&&ln>=p.w&&ln<=p.e&&p.ll.some(q=>hit(la,ln,q[0])&&!q.slice(1).some(h=>hit(la,ln,h))))},
    _text(list){return list.map(p=>{const v=this._d.villages[p.v];
      return `<b>${p.no?'Survey No. '+esc(p.no):'No valid survey number'}</b>${p.note?` (${esc(p.note)})`:''}<br>${esc(v.name)} village${v.mandal?' · '+esc(v.mandal)+' mandal':''} · ${p.ha} ha<br>Inside forest compartments: ${p.forest} ha`+
        (p.big?'<br><span style="color:#8a5a00">Large number, mostly forest: check whether it is the forest block itself.</span>':'')}).join('<hr style="margin:6px 0">')},
    _tap(e){const l=this.find(e.latlng);if(l.length){this._own=L.popup({maxWidth:280}).setLatLng(e.latlng).setContent(this._text(l));this._own.openOn(this._map)}},
    _more(e){const p=e.popup,el=p.getElement&&p.getElement().querySelector('.leaflet-popup-content');if(!el||p===this._own)return;
      const l=this.find(p.getLatLng());if(!l.length)return;
      const n=document.createElement('div');n.className='atr-sv-line';n.innerHTML=this._text(l);el.appendChild(n);
      p._updateLayout();p._updatePosition();p._adjustPan();}
  }))();
})();

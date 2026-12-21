(()=>{
const root=document.getElementById('adminWrap'),home=document.getElementById('ssV3Overview');
root.classList.add('cyber-city');
const hero=home.querySelector('.neon-hero'),metrics=document.getElementById('ccMetrics'),queue=document.getElementById('workQueue');
for(const el of [home,...home.children,hero,document.getElementById('deskArt'),hero.querySelector('.cc-actions')]){
 for(const key of ['display','grid-template-columns','grid-column','grid-row','padding','inset','height','min-height','width','max-width'])el.style.removeProperty(key)
}
home.prepend(document.getElementById('daily'));document.getElementById('daily').after(metrics);metrics.after(queue);queue.after(hero);
hero.classList.add('cyber-voice');
const chart=home.querySelector('.neon-primary-grid');
if(chart){queue.after(chart);chart.after(hero)}
const input=document.getElementById('deskCommandBar');
if(input)hero.after(input);

const summary=hero.firstElementChild;summary.hidden=true;
const city=document.createElement('div');city.className='cyber-brand';city.innerHTML='<span>SMART SERVICES</span><strong>Night City</strong><small>مركز إدارة المتجر</small>';
document.querySelector('#ssV3Sidebar .cc-brand').after(city);
for(const el of document.querySelectorAll('#ssV3Sidebar button[data-cc-key]')){el.title=el.textContent.trim();el.setAttribute('aria-label',el.title)}
})();

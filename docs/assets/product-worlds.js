/* SmartServices Product Worlds: presentation only, existing catalogue and checkout callbacks. */
(function (global) {
  'use strict';
  const doc=global.document, W=[
    {key:'ai',ar:'الذكاء الاصطناعي',en:'AI & development',titleAr:'من فكرة صغيرة إلى مشروع كامل.',titleEn:'AI for your next idea.',descAr:'أدوات للكتابة والتفكير والبرمجة، اختر اشتراكك حسب شغلك.',descEn:'Find subscriptions for writing, thinking and building your next project.',category:/ذكاء|برمجة|\bai\b|coding|develop/i,products:/chatgpt|claude|gemini|muse|grok|codex|cursor|شات|كلود|جيميني/i,preferred:[/chatgpt|شات/i,/claude|كلود/i,/muse/i,/gemini|جيميني/i]},
    {key:'design',ar:'التصميم',en:'Design & creation',titleAr:'حوّل فكرتك إلى تصميم.',titleEn:'Make your ideas visible.',descAr:'اشتراكات للتصميم والمونتاج وصناعة المحتوى.',descEn:'Discover subscriptions for design, editing and creative production.',category:/تصميم|مونتاج|design|editing|creativ/i,products:/canva|figma|capcut|picsart|adobe|freepik|veo|كانفا|كاب كات/i,preferred:[/canva|كانفا/i,/capcut|كاب كات/i,/picsart/i,/veo/i]},
    {key:'learning',ar:'التعلّم',en:'Courses & learning',titleAr:'مهارة جديدة تبدأ هنا.',titleEn:'Make room to learn.',descAr:'استكشف اشتراكات الكورسات والمنصات التعليمية المتوفرة.',descEn:'Explore available courses and learning platform subscriptions.',category:/كورسات|تعليم|courses|learning/i,products:/\bedx\b|udemy|coursera|duolingo|كورس/i,preferred:[/\bedx\b/i,/udemy/i,/coursera/i]},
    {key:'privacy',ar:'الخصوصية',en:'Privacy & connection',titleAr:'اتصال بطريقتك.',titleEn:'Stay connected, your way.',descAr:'تصفّح اشتراكات VPN وخدمات الاتصال المناسبة لأجهزتك.',descEn:'Browse VPN and connectivity subscriptions for your devices.',category:/vpn|حماية|خصوصية|privacy|اتصالات/i,products:/vpn|surfshark|proton|express|esim|شريحة/i,preferred:[/express\s*vpn/i,/surfshark/i,/proton/i,/esim|شريحة/i]}
  ];
  const logos=[[/chatgpt|شات/i,'chatgpt'],[/claude|كلود/i,'claude'],[/gemini|جيميني/i,'gemini'],[/muse/i,'muse'],[/grok/i,'grok'],[/codex/i,'chatgpt'],[/canva|كانفا/i,'canva'],[/capcut|كاب كات/i,'capcut'],[/picsart/i,'picsart'],[/grammarly/i,'grammarly'],[/spotify/i,'spotify'],[/youtube/i,'youtube'],[/outlook/i,'outlook'],[/autodesk/i,'autodesk'],[/\bedx\b/i,'edx'],[/udemy/i,'udemy'],[/coursera/i,'coursera'],[/express\s*vpn/i,'express'],[/surfshark/i,'surfshark'],[/proton/i,'proton'],[/esim|شريحة/i,'esim'],[/amazon prime|amazon/i,'amazon'],[/zoom/i,'zoom'],[/render/i,'render'],[/wispr/i,'wispr'],[/telegram|تيليجرام/i,'telegram'],[/office|windows|مايكروسوفت|اوفيس/i,'ms365']];
  // Separate original service illustrations (not manufacturer UI screenshots).
  // Brand-specific morphology, shared accessible motion controls, no fabricated product capabilities.
  const TYPES=[
    [/chatgpt|شات/i,'chat','chatgpt','#cce0d9'],[/claude|كلود/i,'code','claude','#ead6c6'],
    [/codex|cursor/i,'terminal','chatgpt','#d0dce9'],[/muse/i,'ideas','muse','#ddd9ec'],
    [/gemini|جيميني|جيميناي|grok/i,'spark','grok','#d8e0ef'],[/canva|كانفا|picsart/i,'design','canva','#d3deec'],
    [/autodesk/i,'model','autodesk','#e1ded6'],[/edx|udemy|coursera/i,'book','edx','#e8dccc'],
    [/grammarly/i,'writing','grammarly','#d3e4df'],[/vpn|surfshark|proton|express/i,'shield','express','#d4e3e7'],
    [/esim|شريحة/i,'sim','esim','#ddd8e7'],[/outlook|اوت لوك/i,'mail','outlook','#d6e3f2'],
    [/office|اوفيس|مايكروسوفت|microsoft|windows/i,'office','ms365','#d5e3f4'],
    [/telegram|تيليجرام/i,'send','telegram','#d6e8f3'],[/spotify/i,'music','spotify','#d2e1d9'],
    [/youtube|amazon prime|veo|netflix|capcut|كاب كات|مونتاج/i,'video','youtube','#eee0db'],[/zoom/i,'meeting','zoom','#d7e4f5'],
    [/wispr/i,'voice','wispr','#dddced'],[/render|hostinger|hosting/i,'server','hostinger','#dfdbee']
  ];
  function graphicType(service){const name=String(service?.name||''),cat=String(service?.cat_label||service?.category||'');return TYPES.find(t=>t[0].test(name))||(/كورسات|تعليم|learn|education|courses?/i.test(cat)?TYPES.find(t=>t[1]==='book'):/vpn|privacy|security|خصوصية|حماية/i.test(cat)?TYPES.find(t=>t[1]==='shield'):/تصميم|creative|design/i.test(cat)?TYPES.find(t=>t[1]==='design'):/\bai\b|ذكاء|coding|develop|برمجة/i.test(cat)?TYPES.find(t=>t[1]==='terminal'):[/./,'pass','default','#dce4ed'])}
  const artObserverState={observer:null,root:null,ratios:new Map()};
  const ART_SHAPES={
    chat:'<g class="sa-a"><rect x="99" y="32" width="146" height="79" rx="13" fill="#f8fafc" stroke="#b5c7c2"/><path d="M118 54h88M118 70h105M118 86h64" stroke="#658c81" stroke-width="5" stroke-linecap="round"/></g><g class="sa-b"><rect x="44" y="100" width="117" height="47" rx="10" fill="#294f49"/><path d="M60 118h81M60 130h48" stroke="#e2f1ec" stroke-width="4" stroke-linecap="round"/></g><circle class="sa-c" cx="256" cy="112" r="10" fill="#7aa99f"/>',
    code:'<g class="sa-a"><rect x="71" y="29" width="190" height="126" rx="12" fill="#202a39" stroke="#758093" stroke-width="2"/><circle cx="89" cy="45" r="4" fill="#e59f81"/><circle cx="103" cy="45" r="4" fill="#e2cc91"/><path d="M71 57h190" stroke="#3b485a"/><path d="m111 77-16 15 16 15m27-30 16 15-16 15" stroke="#e4b290" stroke-width="5" fill="none" stroke-linecap="round"/><path d="M173 78h66m-66 14h42m-42 14h58M95 131h107" stroke="#91a6c0" stroke-width="4" stroke-linecap="round"/></g><rect class="sa-c" x="209" y="122" width="7" height="13" fill="#e7cc99"/>',
    terminal:'<g class="sa-a"><rect x="82" y="36" width="184" height="119" rx="9" fill="#1d3047"/><path d="m99 67 17 12-17 12M125 93h37" stroke="#a6c9fd" stroke-width="4" fill="none" stroke-linecap="round"/><path d="M98 113h132m-132 13h95m-95 13h115" stroke="#6d8bab" stroke-width="5" stroke-linecap="round"/></g><g class="sa-b"><rect x="47" y="23" width="76" height="64" rx="9" fill="#f7fafc"/><path d="m67 47 16 12-16 12m24 0h15" fill="none" stroke="#356394" stroke-width="4" stroke-linecap="round"/></g>',
    ideas:'<path class="sa-b" d="M94 45l65 36m0 0 70-42m-70 42 71 45m-71-45-50 52" stroke="#687dad" stroke-width="3" stroke-linecap="round" stroke-dasharray="5 5"/><g class="sa-a"><circle cx="158" cy="82" r="29" fill="#f8fafc" stroke="#95a2c2" stroke-width="3"/><path d="m148 82 8 9 13-18" fill="none" stroke="#5375ad" stroke-width="4"/></g><g class="sa-c" fill="#536b9e"><circle cx="92" cy="44" r="19"/><circle cx="230" cy="38" r="19"/><circle cx="230" cy="126" r="19"/><circle cx="107" cy="133" r="19"/></g>',
    spark:'<g class="sa-a"><circle cx="163" cy="87" r="65" fill="#eaf1ff" stroke="#acbddb"/><path d="M163 31q9 43 53 56-44 12-53 56-12-44-55-56 43-13 55-56Z" fill="#476eba"/><path d="M220 43q3 17 20 21-17 3-20 20-4-17-21-20 17-4 21-21Z" fill="#8fb1e6"/></g><path class="sa-b" d="M60 126c39-26 91-31 132-7s65 17 73-4" stroke="#426aa4" stroke-width="3" fill="none"/>',
    design:'<g class="sa-a"><rect x="126" y="19" width="112" height="142" rx="9" transform="rotate(9 182 90)" fill="#20344d"/><rect x="137" y="31" width="90" height="118" rx="2" transform="rotate(9 182 90)" fill="#f8f2e7"/><circle cx="191" cy="67" r="26" fill="#79a5d9"/><path d="M150 83l39-25 23 43-42 20z" fill="#e69e7e"/><path d="M180 111h37v29h-37z" fill="#2d4a74"/></g><g class="sa-b"><rect x="48" y="62" width="81" height="80" rx="5" transform="rotate(-12 89 102)" fill="#f7f3e8"/><path d="M59 74h28v24H59z" fill="#e29e7d"/><path d="M91 74h28v24H91z" fill="#79a5d9"/><path d="M59 102h28v25H59z" fill="#435c83"/><path d="M91 102h28v25H91z" fill="#d3bc98"/></g>',
    model:'<g class="sa-a" fill="#e7edf3" stroke="#526a83" stroke-width="2"><path d="m160 25 76 38-76 43-76-43Z"/><path d="M84 63v67l76 38v-62Z" fill="#9bb1c4"/><path d="M160 106v62l76-38V63Z" fill="#6c879f"/><path d="m160 25 0 81M84 63l76 43 76-43" fill="none"/></g><path class="sa-b" d="M43 138l117 29 118-30m-117 30v-48" fill="none" stroke="#8d9daa" stroke-width="2" stroke-dasharray="5 4"/>',
    book:'<g class="sa-a"><rect x="57" y="41" width="175" height="114" rx="5" fill="#c9bda4" transform="rotate(-7 145 98)"/><path d="M60 38q45-16 87 8v101q-42-23-87-7Z" fill="#fbf5e6"/><path d="M147 46q42-24 87-8v102q-45-16-87 7Z" fill="#f4ead4"/><path d="M73 57h56m-56 13h42m-42 13h56m30-26h55m-55 13h45" stroke="#9aa2ae" stroke-width="4" stroke-linecap="round"/></g><g class="sa-b"><rect x="214" y="43" width="61" height="78" transform="rotate(13 245 82)" fill="#faf3dc" stroke="#a29378" stroke-width="3"/><path d="m245 57 4 12 13 1-10 8 3 13-10-7-10 7 3-13-10-8 13-1z" fill="#ac8f52"/></g>',
    writing:'<g class="sa-a"><rect x="99" y="24" width="134" height="139" rx="6" fill="#f8f9f4" stroke="#9bb0a8" stroke-width="2"/><path d="M117 52h97m-97 17h78m-78 17h94m-94 17h64m-64 17h87" stroke="#92aba2" stroke-width="5" stroke-linecap="round"/></g><g class="sa-b"><circle cx="231" cy="116" r="29" fill="#497a70"/><path d="m219 116 9 10 15-21" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round"/></g>',
    shield:'<path class="sa-b" d="M48 96c45-65 76 62 122 0s81-59 103 14" fill="none" stroke="#638c9c" stroke-width="3" stroke-dasharray="6 5"/><g class="sa-a"><path d="M160 24 220 46v46q-2 47-60 74-58-27-60-74V46Z" fill="#517b8c" stroke="#edf5f6" stroke-width="4"/><path d="m137 88 16 18 31-39" fill="none" stroke="#f5fcfc" stroke-width="7" stroke-linecap="round"/></g><circle class="sa-c" cx="48" cy="96" r="11" fill="#f5f9fa"/><circle class="sa-c" cx="273" cy="110" r="11" fill="#f5f9fa"/>',
    sim:'<g class="sa-a"><path d="M124 23h69l42 43v91H124q-12 0-12-12V36q0-13 12-13Z" fill="#f3effa" stroke="#9c94b2" stroke-width="2"/><rect x="135" y="83" width="79" height="56" rx="9" fill="#c2a87a"/><path d="M174 84v54m-40-28h81" stroke="#f4e4c9" stroke-width="3"/></g><g class="sa-b" fill="none" stroke="#7b8db5" stroke-width="4" stroke-linecap="round"><path d="M57 92q18-22 36 0m-28 10q10-12 20 0"/><circle cx="75" cy="112" r="2" fill="#7b8db5"/></g>',
    mail:'<g class="sa-a"><rect x="65" y="50" width="190" height="111" rx="10" fill="#5279aa"/><path d="m67 51 92 68 96-68" fill="#a0bfe2" stroke="#cfe0f3" stroke-width="3"/></g><g class="sa-b"><rect x="145" y="22" width="83" height="78" rx="4" fill="#f7fafd"/><path d="M158 39h54m-54 13h43m-43 13h50" stroke="#8ea8c8" stroke-width="4" stroke-linecap="round"/></g>',
    office:'<g class="sa-a"><rect x="103" y="26" width="116" height="125" rx="7" fill="#fbfcfe" stroke="#93acd0"/><path d="M120 50h82m-82 15h72m-72 15h82m-82 15h50" stroke="#6a91c4" stroke-width="5" stroke-linecap="round"/></g><g class="sa-b"><rect x="187" y="75" width="81" height="73" rx="7" fill="#608e87"/><path d="M201 88h53v46h-53ZM201 103h53m-53 16h53m-27-31v46" stroke="#dfefec" stroke-width="3" fill="none"/></g><rect class="sa-c" x="62" y="45" width="61" height="65" rx="7" fill="#456da9"/><path d="M77 61h29m-29 11h29m-29 11h20" stroke="#f4f8ff" stroke-width="4" stroke-linecap="round"/>',
    send:'<g class="sa-a"><path d="M49 66 260 23l-48 135-71-51-35 34 6-44Z" fill="#6a9bc2" stroke="#e8f5ff" stroke-width="3"/><path d="m113 97 112-55-84 65" fill="none" stroke="#eff9ff" stroke-width="3"/></g><path class="sa-b" d="M42 133h76m-61 13h39" stroke="#8fb0cb" stroke-width="4" stroke-linecap="round"/>',
    music:'<g class="sa-a"><circle cx="166" cy="91" r="67" fill="#253f3a" stroke="#8fac9f" stroke-width="5"/><circle cx="166" cy="91" r="42" fill="none" stroke="#50776c" stroke-width="2"/><circle cx="166" cy="91" r="12" fill="#d5e7df"/><circle cx="166" cy="91" r="4" fill="#35745d"/></g><g class="sa-b" stroke="#4c806e" stroke-width="6" stroke-linecap="round"><path d="M64 71v40m-16-30v20m32-40v60m175-47v36m-16-54v72m32-50v29"/></g>',
    video:'<g class="sa-a"><rect x="64" y="32" width="197" height="124" rx="11" fill="#252e3b" stroke="#61748b" stroke-width="2"/><rect x="77" y="45" width="171" height="89" rx="5" fill="#bb8d82"/><path d="M77 129l64-55 43 32 34-25 30 48Z" fill="#70516b"/><path d="m149 65 37 25-37 25Z" fill="#f9f7f3"/><path d="M83 144h154" stroke="#93a0af" stroke-width="4" stroke-linecap="round"/></g><circle class="sa-c" cx="154" cy="144" r="5" fill="#f1d7be"/>',
    meeting:'<g class="sa-a"><rect x="58" y="42" width="204" height="119" rx="9" fill="#415f8e"/><rect x="72" y="56" width="176" height="91" rx="5" fill="#edf3ff"/><path d="M160 57v90M73 102h175" stroke="#b4c6e3" stroke-width="3"/><g fill="#7f9fc9"><circle cx="113" cy="73" r="11"/><circle cx="207" cy="73" r="11"/><circle cx="113" cy="119" r="11"/><circle cx="207" cy="119" r="11"/></g></g><g class="sa-b"><rect x="220" y="25" width="54" height="39" rx="7" fill="#f8faff"/><path d="M232 36h18v17h-18Zm18 5 10-5v18l-10-5" fill="#4776b6"/></g>',
    voice:'<g class="sa-a"><rect x="135" y="27" width="50" height="85" rx="25" fill="#526795" stroke="#f4f7ff" stroke-width="3"/><path d="M118 88v5q0 42 42 42t42-42v-5M160 135v22m-28 0h56" fill="none" stroke="#526795" stroke-width="5" stroke-linecap="round"/></g><g class="sa-b" stroke="#7f96bd" stroke-width="5" stroke-linecap="round"><path d="M50 70v51m17-70v89m17-69v46m153-46v46m17-66v89m17-70v51"/></g>',
    server:'<g class="sa-a" fill="#34465f" stroke="#96a8c3" stroke-width="2"><rect x="92" y="23" width="147" height="37" rx="6"/><rect x="92" y="68" width="147" height="37" rx="6"/><rect x="92" y="113" width="147" height="37" rx="6"/></g><g class="sa-c" fill="#92cfca"><circle cx="107" cy="42" r="4"/><circle cx="107" cy="87" r="4"/><circle cx="107" cy="132" r="4"/></g><path class="sa-b" d="M122 42h99m-99 45h99m-99 45h99" stroke="#7d91af" stroke-width="4" stroke-linecap="round"/>',
    pass:'<g class="sa-a"><rect x="85" y="36" width="157" height="111" rx="11" transform="rotate(-6 163 91)" fill="#f8fafc" stroke="#aab9cf" stroke-width="2"/><path d="M104 61h119m-119 14h76m-76 32h92" stroke="#96a7be" stroke-width="4" stroke-linecap="round"/></g><g class="sa-b"><circle cx="229" cy="117" r="22" fill="#5279aa"/><path d="m219 116 8 9 13-17" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/></g>'
  };
  function logoFor(item,asset){
    if(/hostinger/i.test(String(item?.name||'')))return '/logos/hostinger.png';
    if(/\bwindows\b/i.test(String(item?.name||'')))return '/logos/windows_mark.svg';
    if(/\bfigma\b/i.test(String(item?.name||'')))return '/logos/figma_mark.png';
    const match=logos.find(([re])=>re.test(String(item?.name||'')));
    return match?'/logos/'+match[1]+'_mark.png':asset(item?.logo_url);
  }
  // Local editorial product photography, one distinct visual per actual service brand.
  // No remote image origins, no text or prices baked into the artwork.
  const PHOTO_TYPES=[
    [/chatgpt|شات/i,'chatgpt'],[/claude|كلود/i,'claude'],[/codex|cursor/i,'codex'],
    [/muse/i,'muse'],[/grok/i,'grok'],[/figma/i,'figma'],[/canva|كانفا/i,'canva'],[/picsart/i,'picsart'],
    [/autodesk/i,'autodesk'],[/\bedx\b/i,'edx'],[/udemy/i,'udemy'],[/grammarly/i,'grammarly'],
    [/express\s*vpn.*(?:\bpc\b|windows|desktop)/i,'express-pc'],[/express\s*vpn.*(?:mobile|android|ios)/i,'express-mobile'],[/express\s*vpn/i,'express'],[/surfshark/i,'surfshark'],[/proton/i,'proton'],[/esim|شريحة/i,'esim'],
    [/outlook|اوت لوك/i,'outlook'],[/windows/i,'windows'],[/office|اوفيس|مايكروسوفت|microsoft/i,'office'],
    [/telegram|تيليجرام/i,'telegram'],[/spotify/i,'spotify'],[/amazon prime|amazon/i,'prime'],
    [/youtube/i,'youtube'],[/veo/i,'veo'],[/zoom/i,'zoom'],[/wispr/i,'wispr'],[/render/i,'render'],[/hostinger/i,'hostinger']
  ];
  function photoFor(item){return PHOTO_TYPES.find(([re])=>re.test(String(item?.name||'')))?.[1]||null}
  const PUBLISHER_REFERENCES=new Set(["chatgpt","claude","express","outlook","surfshark","canva","picsart","edx","udemy","grammarly","proton","office","telegram","spotify","prime","youtube","zoom","wispr","grok","codex","render","esim","autodesk","veo","hostinger","figma","windows","muse","express-pc","express-mobile"]);
  const BRAND_NAMES={"chatgpt":"ChatGPT","claude":"Claude","codex":"Codex","muse":"Muse AI","grok":"Grok","canva":"Canva","picsart":"Picsart","autodesk":"Autodesk","edx":"edX","udemy":"Udemy","grammarly":"Grammarly","express":"ExpressVPN","surfshark":"Surfshark","proton":"Proton VPN","esim":"eSIM","outlook":"Outlook","office":"Microsoft 365","windows":"Windows","telegram":"Telegram","spotify":"Spotify","prime":"Prime Video","youtube":"YouTube","veo":"Google Flow","zoom":"Zoom","wispr":"Wispr Flow","render":"Render","hostinger":"Hostinger","figma":"Figma","express-pc":"ExpressVPN (PC)","express-mobile":"ExpressVPN (mobile)"};
  function makeServiceArt(item,asset,en){
    const type=graphicType(item),art=node('div','service-motion-art');
    art.dataset.artType=type[1];art.style.setProperty('--service-ground',type[3]);art.setAttribute('aria-hidden','true');
    art.innerHTML='<svg viewBox="0 0 320 180" class="service-shape" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><ellipse cx="161" cy="157" rx="105" ry="12" fill="#263246" opacity=".12"/>'+ART_SHAPES[type[1]]+'</svg>';
    const key=photoFor(item);
    if(key&&PUBLISHER_REFERENCES.has(key)){
      const official=true;
      const photo=node('img','service-photo');photo.alt='';photo.width=768;photo.height=432;photo.loading='lazy';photo.decoding='async';
      let fallback=!official;
      function ready(){
        art.classList.add('photo-ready');
        if(!fallback){
          art.classList.add('reference-ready');
          art.dataset.referenceLayout=photo.naturalWidth/photo.naturalHeight>1.15?'landscape':'portrait';
          art.dataset.reference='publisher';
          art.title=en?'Publisher reference image — plan details may differ':'صورة مرجعية من الناشر، قد تختلف تفاصيل الباقة';
        }else{
          art.classList.remove('reference-ready');art.dataset.reference='illustration';
          art.title=en?'Illustrative artwork':'تصميم توضيحي للخدمة';
        }
      }
      photo.addEventListener('load',ready);
      photo.addEventListener('error',()=>{photo.remove();art.classList.remove('photo-ready','reference-ready');art.classList.add(type[1]==='pass'?'brand-only':'functional-illustration');art.dataset.reference=type[1]==='pass'?'brand':'illustration';art.title=en?'Illustrative service motion':'رسم متحرك توضيحي للخدمة'});
      photo.src=(official?'/assets/service-reference/frames/':'/assets/service-art/')+key+'.webp';art.dataset.photo=key;art.append(photo);
      if(photo.complete&&photo.naturalWidth)ready();
      if(official){const brandName=node('span','service-reference-name',BRAND_NAMES[key]);art.append(brandName)}
    }else{const functional=type[1]!=='pass';art.classList.add(functional?'functional-illustration':'brand-only');art.dataset.reference=functional?'illustration':'brand';art.title=functional?(en?'Illustrative service motion — not a product screenshot':'موشن توضيحي للخدمة، وليس لقطة فعلية للواجهة'):(en?'Service brand mark; publisher image unavailable':'شعار الخدمة؛ لا توجد صورة موثقة للواجهة');if(key)art.dataset.photo=key;}
    // Prefer a matched local brand mark, otherwise preserve the real configured logo.
    const img=node('img','service-brand-mark');img.alt='';img.width=42;img.height=42;img.loading='lazy';img.decoding='async';img.src=logoFor(item,asset);img.addEventListener('error',()=>{img.src='/bot_logo.png'},{once:true});art.append(img);
    return art;
  }
  function enhanceCatalogue(grid,services,options){
    if(!grid)return;artObserverState.observer?.disconnect();artObserverState.ratios.clear();artObserverState.root=grid;
    const byId=new Map(services.map(s=>[String(s.id),s]));
    const observer=typeof global.IntersectionObserver==='function'?new global.IntersectionObserver(entries=>{for(const e of entries)artObserverState.ratios.set(e.target,e.isIntersecting?e.intersectionRatio:0);const visible=[...artObserverState.ratios].filter(([el,ratio])=>ratio>=.3&&!el.hidden).sort((a,b)=>b[1]-a[1]);const lead=state.paused||reduced()||doc.hidden?null:visible[0]?.[0];for(const el of artObserverState.ratios.keys())el.classList.toggle('service-in-view',el===lead);},{threshold:[0,.3,.6,.9]}):null;
    artObserverState.observer=observer;
    grid.querySelectorAll('.p-card[data-service-id]').forEach(card=>{
      const item=byId.get(card.dataset.serviceId),media=card.querySelector('.p-media');if(!item||!media||media.querySelector('.service-motion-art'))return;
      const poster=media.querySelector('img');if(!poster)return;
      poster.classList.add('service-original-poster');poster.hidden=true;
      const art=makeServiceArt(item,options.asset,options.en);media.append(art);media.dataset.visualMode='motion';
      const brand=card.querySelector('.p-logo');if(brand)brand.src=logoFor(item,options.asset);
      const toggle=node('button','service-image-toggle',options.en?'Image':'الصورة');toggle.type='button';toggle.setAttribute('aria-label',options.en?'Switch between product artwork and original image':'التبديل بين شكل الخدمة والصورة الأصلية');toggle.setAttribute('aria-pressed','false');
      toggle.addEventListener('click',e=>{e.stopPropagation();const show=media.dataset.visualMode==='motion';media.dataset.visualMode=show?'image':'motion';if(show&&!poster.getAttribute('src')&&poster.dataset.posterSrc)poster.src=poster.dataset.posterSrc;poster.hidden=!show;art.hidden=show;toggle.textContent=show?(options.en?'Motion':'موشن'):(options.en?'Image':'الصورة');toggle.setAttribute('aria-pressed',String(show));});
      const tools=card.querySelector('.p-tools');(tools||media).append(toggle);if(observer)observer.observe(art);
    });
  }
  function refreshCardMotion(){
    const r=artObserverState.root;if(!r)return;
    r.classList.toggle('service-motion-paused',state.paused||reduced()||doc.hidden);
    if(state.paused||reduced())r.querySelectorAll('.service-in-view').forEach(x=>x.classList.remove('service-in-view'));
    else if(artObserverState.observer)r.querySelectorAll('.service-motion-art').forEach(x=>{artObserverState.observer.unobserve(x);artObserverState.observer.observe(x)});
  }
  const state={signature:'',root:null,observer:null,ratios:new Map(),active:null,context:null,paused:false,mq:null,bound:false,options:null,worlds:[]};
  function eligible(s){return s&&s.id!=null&&String(s.id)&&String(s.name||'')&&Number.isFinite(Number(s.price_egp))&&Number(s.price_egp)>0&&(s.stock==null||Number(s.stock)>0)}
  function group(services){
    const available=(Array.isArray(services)?services:[]).filter(eligible);
    const used=new Set(),result=[];
    for(const w of W){
      const items=available.filter(s=>!used.has(String(s.id))&&(w.category.test(String(s.cat_label||'')+' '+String(s.category||''))||w.products.test(String(s.name))));
      if(!items.length)continue;
      items.forEach(s=>used.add(String(s.id)));
      const ordered=[...items].sort((a,b)=>Number(b.sold_count||0)-Number(a.sold_count||0));
      const picked=[],seen=new Set();
      for(const pattern of w.preferred){const s=ordered.find(s=>!seen.has(String(s.id))&&pattern.test(String(s.name)));if(s){picked.push(s);seen.add(String(s.id))}if(picked.length===3)break}
      for(const s of ordered){if(picked.length>=3)break;if(!seen.has(String(s.id))){picked.push(s);seen.add(String(s.id))}}
      result.push({...w,items,picked});
    }
    if(!result.length&&available.length)result.push({...W[0],key:'other',ar:'خدمات رقمية',en:'Digital subscriptions',titleAr:'اكتشف اشتراكك القادم.',titleEn:'Find your next subscription.',descAr:'تصفّح الخدمات المتوفرة في المتجر.',descEn:'Browse the available services in the store.',items:available,picked:available.slice(0,3)});
    return result;
  }
  const node=(tag,css,txt)=>{const e=doc.createElement(tag);if(css)e.className=css;if(txt!=null)e.textContent=txt;return e};
  function scene(key,en){
    const ai='<div class="world-paper world-note prop" data-prop="note" dir="'+(en?'ltr':'rtl')+'"><small>'+(en?'IDEA':'فكرة')+'</small>'+(en?'Draft a plan for my next project.':'اكتب خطة لمشروعي القادم.')+'</div><svg class="world-arrow" viewBox="0 0 100 60" aria-hidden="true"><path d="M7 49 Q38 1 89 24M72 9l17 15-20 8"/></svg><div class="world-paper world-doc prop" data-prop="doc"><h3>Project plan</h3><span class="doc-photo"></span><span class="doc-line"></span><span class="doc-line short"></span><span class="doc-check">✓</span><span class="doc-check">✓</span><span class="doc-check">✓</span></div>';
    const design='<div class="world-swatches prop" data-prop="swatches"><b></b><b></b><b></b><b></b></div><div class="world-tablet prop" data-prop="tablet"><div class="world-poster"><span class="shape1 prop" data-prop="shape"></span><span class="shape2 prop" data-prop="shape"></span><span class="shape3 prop" data-prop="shape"></span><b>MAKE<br>IT.</b></div></div>';
    const learning='<div class="world-book prop" data-prop="book"><div class="world-book-page"><strong>Course notes</strong><i></i><i></i><i></i><i></i><i></i></div><div class="world-book-page"><strong>Learning path</strong><i></i><i></i><i></i><span class="book-progress prop" data-prop="progress"></span></div></div><div class="world-cert prop" data-prop="certificate"><strong>✦</strong><h3>New skill</h3></div>';
    const privacy='<svg class="world-route" viewBox="0 0 500 330" aria-hidden="true"><path d="M50 110 C140 -6 160 162 250 166 S360 247 457 239"/><path d="M50 110Q245 280 457 239"/><path d="M140 50Q255 170 400 72"/></svg><div class="world-node one prop" data-prop="connection"><svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="12" rx="2"/><path d="M2 20h20M9 16v4m6-4v4"/></svg></div><div class="world-shield prop" data-prop="shield"><svg viewBox="0 0 24 24"><path d="m5 12 5 5L20 7"/></svg></div><div class="world-node two prop" data-prop="connection"><svg viewBox="0 0 24 24"><rect x="7" y="2" width="10" height="20" rx="2"/><path d="M10 18h4"/></svg></div>';
    return '<div class="world-art" aria-hidden="true">'+({ai,design,learning,privacy,other:ai}[key]||ai)+'</div>';
  }
  function cleanMotion(){if(state.context){state.context.revert();state.context=null}}
  function reduced(){return !!state.mq?.matches}
  function runMotion(stage){
    cleanMotion();if(!stage||state.paused||reduced()||doc.hidden)return;
    const g=global.gsap,art=stage.querySelector('.world-art');if(!art||!g)return;
    const get=k=>art.querySelectorAll('[data-prop="'+k+'"]');
    state.context=g.context(()=>{
      const t=g.timeline({defaults:{ease:'power3.out',overwrite:'auto'}});
      const p=stage.dataset.world;
      if(p==='ai'||p==='other'){
        t.from(get('note'),{x:-45,y:52,rotation:-13,opacity:0,duration:.8},0)
         .fromTo(art.querySelectorAll('.world-arrow path'),{strokeDasharray:130,strokeDashoffset:130},{strokeDashoffset:0,duration:.55,ease:'power2.inOut'},.35)
         .from(get('doc'),{x:65,y:45,rotationY:-36,scale:.65,opacity:0,duration:1.10},.65)
         .from(art.querySelectorAll('.doc-check'),{x:8,opacity:0,duration:.25,stagger:.13},1.24);
      }else if(p==='design'){
        t.from(get('swatches'),{x:-50,y:40,rotation:-25,opacity:0,duration:.85},0)
         .from(get('tablet'),{y:85,rotationY:-35,scale:.75,opacity:0,duration:.95},.12)
         .from(get('shape'),{scale:.1,rotation:-25,opacity:0,duration:.48,stagger:.11},.65);
      }else if(p==='learning'){
        t.from(get('book'),{y:55,scale:.8,rotationY:65,opacity:0,duration:1.05},0)
         .from(get('progress'),{scaleX:0,transformOrigin:'left center',duration:.65},.65)
         .from(get('certificate'),{x:35,y:-45,scale:.7,opacity:0,duration:1},.96);
      }else if(p==='pass'){
        t.from(get('pass'),{y:55,rotationY:-65,scale:.66,opacity:0,duration:1.12},0);
      }else if(p==='privacy'){
        t.from(get('connection'),{y:40,scale:.7,opacity:0,stagger:.18,duration:.7},0)
         .from(art.querySelectorAll('.world-route path'),{opacity:0,strokeDashoffset:90,stagger:.11,duration:1.05},.25)
         .from(get('shield'),{y:-60,scale:.6,rotationY:-80,opacity:0,duration:1},.63);
      }
    },stage);
  }
  function setActive(key,animate=true){
    const stage=state.root?.querySelector('.world-stage[data-world="'+key+'"]');
    if(!stage)return;
    state.root.querySelectorAll('.world-chapter').forEach(chapter=>{chapter.hidden=chapter.id!=='world-'+key});
    if(state.active!==key){state.active=key;state.root.querySelectorAll('.world-nav button[data-world]').forEach(b=>b.setAttribute('aria-current',String(b.dataset.world===key)));if(animate)runMotion(stage)}
  }
  function bindObserver(root){
    state.observer?.disconnect();state.ratios.clear();
    const selected=()=>root.querySelector('.world-chapter:not([hidden]) .world-stage');
    if(!('IntersectionObserver' in global)){runMotion(selected());return}
    state.observer=new global.IntersectionObserver(entries=>{
      const stage=selected();
      const observation=entries.find(e=>e.target===stage);
      if(!observation)return;
      if(observation.isIntersecting&&observation.intersectionRatio>=.22){if(!state.context)runMotion(stage);}
      else cleanMotion();
    },{threshold:[0,.22,.35,.5,.7,.9]});
    root.querySelectorAll('.world-stage').forEach(e=>state.observer.observe(e));
  }
  function bindGlobals(){
    if(state.bound)return;state.bound=true;
    state.mq=global.matchMedia?.('(prefers-reduced-motion: reduce)');
    doc.addEventListener('toggle',e=>{
      const menu=e.target;if(!(menu instanceof global.HTMLElement)||!menu.matches('.p-more[open]'))return;
      doc.querySelectorAll('.p-more[open]').forEach(other=>{if(other!==menu)other.open=false});
    },true);
    doc.addEventListener('click',e=>{if(!e.target.closest?.('.p-more'))doc.querySelectorAll('.p-more[open]').forEach(menu=>menu.open=false)});
    doc.addEventListener('keydown',e=>{if(e.key!=='Escape')return;const menu=doc.querySelector('.p-more[open]');if(menu){menu.open=false;menu.querySelector('summary')?.focus();e.preventDefault();e.stopPropagation()}},true);

    state.mq?.addEventListener?.('change',()=>{if(reduced())cleanMotion();updatePause();refreshCardMotion();global.CompactShowcase?.setPaused(state.paused||reduced())});
    doc.addEventListener('visibilitychange',()=>{if(doc.hidden)cleanMotion();else if(state.active)runMotion(state.root?.querySelector('.world-stage[data-world="'+state.active+'"]'));refreshCardMotion()});
  }
  function updatePause(){
    const en=state.options?.en;
    for(const b of [state.root?.querySelector('#worldMotionPause'),doc.getElementById('cardsMotionPause')]){
      if(!b)continue;b.setAttribute('aria-pressed',String(state.paused||reduced()));
      b.disabled=reduced();b.textContent=reduced()?(en?'Motion reduced':'الحركة مخفضة'):(state.paused?(en?'Play motion':'تشغيل الحركة'):(en?'Pause motion':'إيقاف الحركة'));
    }
  }
  function render(root,services,options){
    if(!root)return;bindGlobals();state.root=root;state.options=options;const en=options.en,worlds=options.ready?group(services):[];state.worlds=worlds;
    const previous=state.active;
    const status=options.ready?'ready':options.loading?'loading':'error';
    const sig=JSON.stringify([en,status,worlds.map(w=>[w.key,w.picked.map(s=>[s.id,s.name,s.price_egp,options.asset(s.logo_url)])])]);
    if(state.signature===sig){root.querySelectorAll('[data-world-price]').forEach(n=>{const s=services.find(s=>String(s.id)===n.dataset.worldPrice);if(s)n.textContent=options.price(s.price_egp)});updatePause();return}
    state.signature=sig;cleanMotion();state.observer?.disconnect();state.ratios.clear();state.active=null;
    const nav=root.querySelector('.world-nav'),list=root.querySelector('.world-list');if(!nav||!list)return;nav.replaceChildren();list.replaceChildren();
    if(!worlds.length){nav.hidden=true;list.append(node('div','world-empty',options.loading?(en?'Loading subscriptions…':'جاري تحميل الاشتراكات…'):(en?'No featured services available.':'لا توجد خدمات مختارة حاليًا.')));updatePause();return}
    nav.hidden=false;nav.append(node('div','world-nav-title',en?'Explore worlds':'استكشف الأقسام'));
    worlds.forEach((w,index)=>{
      const label=en?w.en:w.ar,num=String(index+1).padStart(2,'0');
      const b=node('button','',null);b.type='button';b.dataset.world=w.key;b.setAttribute('aria-current','false');b.append(node('span','world-num',num),node('span','',label));
      b.addEventListener('click',()=>{state.ratios.clear();setActive(w.key);});
      nav.append(b);
      const chapter=node('article','world-chapter');chapter.id='world-'+w.key;chapter.hidden=true;b.setAttribute('aria-controls',chapter.id);
      const stage=node('div','world-stage');stage.dataset.world=w.key;
      const bg=node('img','world-bg');bg.alt='';bg.decoding='async';bg.loading=index===0?'eager':'lazy';bg.width=832;bg.height=466;bg.src='/assets/product-worlds/'+(w.key==='other'?'ai':w.key)+'.webp';
      const copy=node('div','world-copy'),kicker=node('span','world-kicker');kicker.append(doc.createElement('i'),node('span','',label));
      const title=node('h2','',en?w.titleEn:w.titleAr),desc=node('p','',en?w.descEn:w.descAr);
      const cta=node('button','world-cta',en?'Explore services':'استكشف الخدمات');cta.type='button';cta.addEventListener('click',()=>options.catalog(w.picked[0]?.cat_label||'ALL'));
      copy.append(kicker,title,desc,cta);
      const visual=node('div','world-visual');visual.setAttribute('aria-hidden','true');visual.innerHTML=scene(w.key,en);
      stage.append(bg,copy,visual);chapter.append(stage);
      const strip=node('div','world-chapter-strip');strip.append(node('p','world-strip-title',en?'Available subscriptions':'اشتراكات متاحة'));
      // The stage CTA opens the category; the row is reserved for products.
      const grid=node('div','world-strip-products');
      w.picked.forEach(s=>{
        const button=node('button','world-product');button.type='button';button.dataset.serviceId=String(s.id);button.setAttribute('aria-label',(en?'View ':'عرض ')+String(s.name));
        const img=node('img','');img.alt='';img.width=38;img.height=38;img.loading='lazy';img.decoding='async';const match=logos.find(([re])=>re.test(String(s.name)));img.src=match?'/logos/'+match[1]+'_mark.png':options.asset(s.logo_url);img.addEventListener('error',()=>{img.src='/bot_logo.png'},{once:true});
        const info=node('span',''),name=node('strong','',String(s.name));name.dir='auto';const price=node('bdi','',options.price(s.price_egp));price.dataset.worldPrice=String(s.id);info.append(name,price);button.append(img,info);button.addEventListener('click',()=>options.open(s.id));grid.append(button);
      });
      strip.append(grid);chapter.append(strip);list.append(chapter);
    });
    const first=worlds.some(w=>w.key===previous)?previous:worlds[0].key;setActive(first,false);bindObserver(root);updatePause();
  }
  function renderProductMotion(stage,item,options){
    if(!stage||!item)return;bindGlobals();cleanMotion();const en=options.en;
    const w=W.find(w=>w.category.test(String(item.cat_label||'')+' '+String(item.category||''))||w.products.test(String(item.name||'')));
    const box=node('div','world-product-motion');box.dataset.world=w?.key||'pass';
    // Neutral real-product stage; avoid decorative generated backplates.
    const copy=node('div','world-motion-details');copy.append(node('small','',PUBLISHER_REFERENCES.has(photoFor(item))?(en?'Publisher visual reference · plan details may differ':'صورة من الناشر • راجع تفاصيل الباقة'):(en?'Service brand mark':'شعار الخدمة')));
    const localLogo=logoFor(item,options.asset);
    const mark=node('img','world-motion-logo');mark.alt='';mark.src=localLogo;mark.addEventListener('error',()=>{mark.src='/bot_logo.png'},{once:true});
    copy.append(mark,node('h3','',String(item.name||'')));
    if(item.duration)copy.append(node('p','',options.translate(item.duration)));
    copy.append(node('bdi','world-motion-price',options.price(item.price_egp)));
    const visual=node('div','world-motion-visual');visual.setAttribute('aria-hidden','true');
    const serviceArt=makeServiceArt(item,options.asset,en);visual.append(serviceArt);
    if(!state.paused&&!reduced())serviceArt.classList.add('service-in-view');
    box.append(copy,visual);stage.replaceChildren(box);runMotion(box);
  }
  function togglePause(){state.paused=!state.paused;refreshCardMotion();if(state.paused)cleanMotion();else if(state.active)runMotion(state.root?.querySelector('.world-stage[data-world="'+state.active+'"]'));global.CompactShowcase?.setPaused(state.paused||reduced());updatePause()}
  function renderCompact(root,services,options){
    if(!global.CompactShowcase)return render(root,services,options);
    bindGlobals();state.options=options;state.root=root;
    global.CompactShowcase.render(root,services,options);
    updatePause();
  }
  global.ProductWorlds={render,renderCompact,togglePause,group,renderProductMotion,enhanceCatalogue,stopMotion:cleanMotion,graphicType,logoFor,photoFor,publisherReferenceFor:item=>PUBLISHER_REFERENCES.has(photoFor(item))};
})(window);

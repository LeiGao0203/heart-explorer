import './style.css';
import { HeartViewer } from './viewer.js';
import { cycleState, phases, mitralInspectionPhases } from './cycle.js';
import { zh, categoryName, viewName } from './locale.js';
import { createIcons, Heart, RotateCcw, Layers, Eye, EyeOff, Scan, Expand, Play, Pause, ArrowUpRight, ArrowRight, Search, X, Info, Tags, Activity, SlidersHorizontal, Move, Focus, Droplets, ChevronRight, Minus, Plus, BookOpen, Settings2, PanelLeftClose } from 'lucide';
const icons={Heart,RotateCcw,Layers,Eye,EyeOff,Scan,Expand,Play,Pause,ArrowUpRight,ArrowRight,Search,X,Info,Tags,Activity,SlidersHorizontal,Move,Focus,Droplets,ChevronRight,Minus,Plus,BookOpen,Settings2,PanelLeftClose};
const icon=n=>`<i data-lucide="${n}"></i>`;
const $=s=>document.querySelector(s);
const escapeHTML=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const app=$('#app');
app.innerHTML=`
<header class="topbar"><a href="./" class="brand" aria-label="心脏探索首页"><span class="brand-mark">${icon('heart')}</span><span>心脏<b>探索</b><small>心脏解剖图谱</small></span></a><div class="specimen-meta"><span class="status-dot"></span> 人体解剖 <span class="divider">/</span> 成人心脏</div><button class="text-button" id="about">${icon('book-open')} 来源与指南</button></header>
<main class="workspace">
<aside class="structure-panel"><div class="panel-title"><span>解剖结构</span><button id="toggle-index" class="icon-button mobile-only" aria-label="收起结构列表">${icon('panel-left-close')}</button><span class="count" id="structure-count">—</span></div><h1>近观心脏，<br>探索解剖。</h1><p class="intro">逐一认识心脏结构，<br>了解它们如何协同工作。</p><label class="search">${icon('search')}<input id="search" placeholder="搜索解剖结构…" aria-label="搜索解剖结构"/><kbd>/</kbd></label><div id="structure-list" class="structure-list"><p class="quiet">正在准备心脏标本…</p></div><button class="reset-link" id="show-all">${icon('rotate-ccw')} 显示全部结构</button><div class="source-credit">解剖来源：Z-Anatomy／BodyParts3D<br><a href="https://github.com/Z-Anatomy/Models-of-human-anatomy" target="_blank" rel="noreferrer">CC BY-SA 4.0 · 查看来源 ${icon('arrow-up-right')}</a></div></aside>
<section class="specimen" aria-label="三维解剖工作区"><div id="viewport"></div><div class="viewport-top"><div class="view-pill"><span class="status-dot"></span><span id="view-name">前面观</span></div><span id="study-note" class="specimen-number">心脏 / 001</span></div><div class="loading" id="loading"><span class="loading-orbit"></span><h2>正在准备心脏标本</h2><p>正在载入解剖结构…</p></div><svg class="orientation" viewBox="0 0 80 80" role="img" aria-label="患者方向轴">${['R','L','S','I','A','P'].map(x=>`<g data-axis="${x}"><line x1="40" y1="40"/><text text-anchor="middle" dominant-baseline="central">${({R:'右',L:'左',S:'上',I:'下',A:'前',P:'后'})[x]}</text></g>`).join('')}</svg><button id="toggle-inspector" class="inspector-toggle" aria-expanded="false">${icon('info')} 详情与选项</button><div class="camera-tools"><button class="icon-button" id="zoom-in" aria-label="放大" title="放大">${icon('plus')}</button><button class="icon-button" id="zoom-out" aria-label="缩小" title="缩小">${icon('minus')}</button><button class="icon-button" id="reset-view" aria-label="重置视角" title="重置视角">${icon('rotate-ccw')}</button></div><div class="viewport-bottom"><span>${icon('move')} 拖动旋转 <b>·</b> 滚动缩放</span><span id="performance">实时三维</span></div><div class="mode-toolbar" role="group" aria-label="观察模式">${[['surface','layers','表面'],['cutaway','scan','剖切'],['transparent','eye','透明'],['exploded','expand','分离'],['flow','droplets','血流']].map(([id,i,n])=>`<button data-mode="${id}" aria-pressed="${id==='surface'}" class="mode-button ${id==='surface'?'active':''}">${icon(i)}<span>${n}</span></button>`).join('')}</div><div class="mode-slider hidden" id="mode-slider"><label id="mode-slider-label" for="section-range">剖切深度</label><input type="range" id="section-range" min="0" max="100" value="52"/><output id="section-value">52%</output></div><div class="flow-legend hidden" id="flow-legend"><span><b class="blue-dot"></b> 低氧血 · 流向肺部</span><span><b class="red-dot"></b> 高氧血 · 流向全身</span><small id="flow-note">脉冲表示前向血流；瓣膜关闭时，过瓣提示暂停。速度仅作示意。</small></div>
<div id="mitral-tools" class="mitral-tools" hidden>
  <div role="group" aria-label="二尖瓣观察方向">
    <button type="button" data-mitral-side="atrial">心房侧</button>
    <button type="button" data-mitral-side="ventricular">心室侧</button>
  </div>
  <div role="group" aria-label="二尖瓣开合对照">
    <button type="button" data-mitral-pose="open" aria-pressed="false">舒张期开放</button>
    <button type="button" data-mitral-pose="closed" aria-pressed="false">收缩期闭合</button>
  </div>
</div></section>
<aside class="inspector"><div class="panel-title"><span>结构详情</span><button id="close-inspector" class="icon-button tablet-only" aria-label="关闭结构详情">${icon('x')}</button>${icon('focus')}</div><div class="selection-header"><span class="category-chip" id="selected-category">完整心脏</span><h2 id="selected-name">一颗心脏，<br>两套循环。</h2><p id="selected-latin" class="latin">心脏</p></div><p id="selected-description" class="description">点击心脏表面或左侧结构列表，了解相应结构的功能与连接关系。</p><div id="selection-controls" class="hidden"><div id="leaflet-controls" class="leaflet-controls"></div><div class="selection-actions"><button id="hide-selected">${icon('eye-off')}<span>隐藏</span></button><button id="isolate-selected">${icon('focus')}<span>单独查看</span></button><button id="highlight-selected" aria-pressed="true">${icon('scan')}<span>高亮</span></button></div><label class="range-label" for="opacity">结构不透明度 <output id="opacity-value">100%</output></label><input type="range" id="opacity" min="5" max="100" value="100"/><div class="connection-box"><span class="eyebrow">解剖连接关系</span><p id="selected-connection"></p></div><p id="selected-limit" class="detail-note"></p><div id="selected-evidence" class="detail-note"></div></div>
<div class="view-options"><div class="panel-title"><span>视图选项</span>${icon('settings-2')}</div><label class="toggle-row" for="labels"><span>${icon('tags')} 解剖标签</span><input type="checkbox" id="labels" class="switch"/></label><label class="toggle-row" for="flow-toggle"><span>${icon('droplets')} 血流箭头</span><input type="checkbox" id="flow-toggle" class="switch"/></label><label class="small-label" for="study-view">解剖专题</label><select id="study-view" disabled><option value="whole">完整心脏</option><option value="mitral">二尖瓣装置</option><option value="tricuspid">三尖瓣装置 · 心房侧</option><option value="valves">四瓣位置关系</option><option value="aortic-root">主动脉根部与冠脉开口</option><option value="aortomitral">主动脉—二尖瓣连续区 · 心室侧</option><option value="right-atrium">右房解剖标志</option><option value="internal">内部结构</option><option value="coronary-sinus">冠状窦与冠状窦瓣</option><option value="coronary-atrial">冠状窦口 · 心房壁关系</option><option value="coronary-venous-junction">心大静脉—冠状窦交界</option><option value="posterior-veins">心脏后方静脉</option><option value="posterior-mcv">心中静脉—冠状窦交界</option><option value="posterior-lv-1">左室下方静脉—冠状窦 · 第 1 源组</option><option value="posterior-lv-2">左室下方静脉—冠状窦 · 第 2 源组</option><option value="posterior-lv-detached">连接未明的左室源分支</option><option value="coronary">冠状动脉与静脉</option></select><label class="small-label" for="camera-view">观察方向</label><select id="camera-view" disabled><option value="free" disabled>自由旋转</option><option value="anterior">前面观 · 从前方观察</option><option value="posterior">后面观 · 从后方观察</option><option value="left">左侧面观</option><option value="right">右侧面观</option><option value="superior">上面观 · 瓣膜平面</option></select><label class="small-label" for="color-mode">结构配色</label><select id="color-mode"><option value="tissue">自然组织色</option><option value="circulation">循环配色</option></select></div><div class="model-note">${icon('info')}<p>用于临床教学与手术解剖参考。重建结构已在详情中标明，仍待解剖专家审阅。</p></div></aside>
</main>
<footer class="cycle-panel"><div class="cycle-controls"><div class="eyebrow">心动周期</div><div class="playback"><button id="play" class="play-button" aria-label="暂停动画">${icon('pause')}</button><div><span id="bpm-display">72</span><span class="unit"> 次/分</span><label for="bpm" class="sr-only">心率</label><input id="bpm" type="range" min="40" max="140" value="72"/></div><select id="speed" aria-label="播放速度"><option value="0.25">0.25×</option><option value="0.6" selected>0.6×</option><option value="1">1×</option></select></div></div><div class="cycle-timeline"><div class="timeline-heading"><span id="phase-name">心室充盈</span><span id="phase-percent">周期进度 65%</span></div><div class="phase-bar">${phases.map(p=>`<button style="flex:${p.to-p.from}" data-phase="${(p.from+p.to)/2}" title="${p.name}" aria-label="查看${p.name}"><span>${p.id==='atrial'?'房缩':p.id==='contraction'?'等容收缩':p.id==='ejection'?'射血':p.id==='relaxation'?'等容舒张':'充盈'}</span></button>`).join('')}<div class="phase-cursor" id="phase-cursor"></div></div><input type="range" id="phase" min="0" max="999" value="650" aria-label="拖动心动周期时间轴"/><p id="phase-note">心室舒张并充盈。</p></div><div class="valve-status"><span class="eyebrow">瓣膜状态</span><div><span>二尖瓣／三尖瓣</span><b id="av-state" class="open">开放</b></div><div><span>主动脉瓣／肺动脉瓣</span><b id="sl-state">关闭</b></div></div></footer>
<dialog id="guide"><button id="close-guide" class="icon-button dialog-close" aria-label="关闭指南">${icon('x')}</button><span class="eyebrow">标本与学习指南</span><h2>了解来源，再探索心脏。</h2><div class="guide-grid"><div><h3>操作方法</h3>
<p>拖动心脏旋转，滚动或双指捏合缩放。使用左侧解剖列表或点击模型表面选择结构。画布获得焦点后，可用左右方向键旋转，用 + 和 − 缩放。</p>
<p><b>剖切</b>可调节源心壁前部的切除范围；<b>透明</b>便于观察结构间关系；<b>分离</b>将命名结构分开显示，分离距离仅作示意。</p>
<p><b>血流</b>显示带方向的路径。蓝色代表含氧量较低，红色代表含氧量较高；血液本身并不是蓝色。肺和体循环组织床不在本标本内。</p>
<p>暂停或拖动时间轴可查看各个阶段。等容收缩和等容舒张均为全部瓣膜关闭的阶段。心率与播放速度分别控制。</p>
</div><div><h3>来源与限制</h3>
<p>几何来源：<a href="https://github.com/Z-Anatomy/Models-of-human-anatomy" target="_blank" rel="noreferrer">Z-Anatomy</a>，基于 BodyParts3D，版权归生命科学数据库中心。改编模型采用 <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noreferrer">CC BY-SA 4.0</a> 许可；原始 BodyParts3D 署名许可为 CC BY-SA 2.1 日本版。</p>
<p>本项目增加了心脏结构筛选、表面材质、优化、教学形变及血流标注。参考模型为解剖图谱，不是患者扫描。周期运动和瓣膜开合为定性示意；心率改变时阶段比例固定。未表示实测压力、射血分数、流速或诊断结论。</p>
<p>基础参考包括 OpenStax 的<a href="https://openstax.org/books/anatomy-and-physiology-2e/pages/19-1-heart-anatomy" target="_blank" rel="noreferrer">心脏解剖</a>与<a href="https://openstax.org/books/anatomy-and-physiology-2e/pages/19-3-cardiac-cycle" target="_blank" rel="noreferrer">心动周期</a>。不完整的房室瓣装置依据源心腔附着轮廓及<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC6033960/" target="_blank" rel="noreferrer">瓣膜外科解剖</a>重建，包括二尖瓣两瓣叶、三尖瓣三瓣叶、腱索连接及新增左室乳头肌群。细部形态、厚度和分支为教学设定，待专家审阅。心房标志和主动脉根部的代表性形态参考<a href="https://link.springer.com/article/10.1007/s00399-017-0535-x" target="_blank" rel="noreferrer">心房解剖</a>及<a href="https://www.annalscts.com/article/view/17037/html" target="_blank" rel="noreferrer">主动脉根部解剖</a>。</p>
<p>冠脉口在原血管交界处修复，可选口缘标示共同边界，不表示实测动脉壁厚。主动脉根部专题可观察三个瓣尖的开闭状态。主动脉—二尖瓣连续区标示未改动的源左室壁表面，其边缘为教学选择，未单独分割纤维组织体积。</p>
<p>心腔、相连血管和内部结构共享空间形变场。瓣根、血流控制点和标签随共同运动，静脉瓣片随自身附着缘运动。运动参考包括<a href="https://scmr.org/wp-content/uploads/2023/12/2000_V2No2_97-108.pdf" target="_blank" rel="noreferrer">正常左室扭转</a>、<a href="https://link.springer.com/article/10.1186/s12880-017-0189-5" target="_blank" rel="noreferrer">房室平面位移</a>及<a href="https://journals.physiology.org/doi/full/10.1152/ajpheart.00131.2010" target="_blank" rel="noreferrer">等容舒张</a>。这些资料指导教学模型，并未验证其数值精度。</p>
<p>肺血管分支已修复交界，并局部重建切断末端和显示管壁。四条肺静脉以人工过渡连接原左房内外轮廓，移除重叠领口和过多的腔内管端。左侧裁切遵循局部开口轮廓；既有房室口和保留的心房表面保持原位。每处过渡沿裁切轴延伸 2 mm，中心线可以斜行。<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC4715466/" target="_blank" rel="noreferrer">远端肺静脉解剖</a>用于指导平顺交界，不提供供体特异尺寸。</p>
<p>主动脉弓与其三个分支和降段现有开放交界，可选择命名分段检查。局部平顺处理为人工设定，动脉壁厚仍未解决。上、下腔静脉通过人工设定的 4 mm 轴向过渡连接原右房内外轮廓。下腔静脉瓣随修复后的下方入口移动；附近界嵴和托达罗腱参考走行延伸到该入口，同时保留科赫三角轮廓。下腔静脉外壁采用朝外法线重建，远端口缘保留原裁切平面。<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC5040420/" target="_blank" rel="noreferrer">腔静脉—三尖瓣峡部及界嵴解剖</a>用于指导区域关系，局部参数并非该供体实测值。</p>
<p>保留源图谱主要走行；修复末端、壁厚及组织纹理为人工教学几何。纤维体积候选尚待源配准，未纳入；全层间隔组织学和传导网络仍未解决。<a href="https://human-organ-atlas.esrf.fr/datasets/1659197537" target="_blank" rel="noreferrer">独立供体 HiP-CT 参考影像</a>来自另一供体，不是这些重建网格的来源。</p>
<p>短血管段单独显示时，在整个周期保留方向提示，标记间距和大小适配可见长度。单独血管及其命名分段保留局部血流提示，仅显示可见源血管内有足够余量的路径段，隐藏邻近部分不显示。这仅改变显示范围，不改变解剖或血流波形。血流提示沿保留管腔及基于源图谱的房室瓣口走行；拖动时间轴可准确重现时相脉冲。下游动脉提示在射血间期持续，只有过瓣提示在闭瓣时停止。血管轮廓保持可见。箭头速度、心腔路径和脉动仅作示意，不代表多普勒、四维血流磁共振或计算流体力学。<a href="https://pmc.ncbi.nlm.nih.gov/articles/PMC4958049/" target="_blank" rel="noreferrer">Secomb《血流动力学》</a>支持区分间歇射血与下游血流。</p>
<p>前降支树的六个源组件现已构成连续表面。选择“左冠状动脉 → 前降支及源分支”可检查。四处局部径向领口保留源中心和末端轮廓，尺寸为人工设定；左主干／回旋支分叉和独立室间隔支交界仍未解决。冠状窦口专题可比较源开口与邻近右房壁，局部剖切随心动周期移动，不重建组织。保留的心房房室边界接近开口，独立配对的开口壁轮廓尚未配准，表面仍未连接。保留已连接的两棵左室下方静脉树及心大、心中静脉交界，一条独立左室源分支仍连接未明。<a id="anatomy-references-link" href="./assets/anatomy-references.json" target="_blank" rel="noreferrer">查看全部五类参考资料及其限制</a>。公开 CT／磁共振资料不是与本标本配准的真值。</p>
<a class="download-link" href="/assets/heart.asset.json" target="_blank">查看模型来源记录 ${icon('arrow-up-right')}</a></div></div></dialog>`;
createIcons({icons});
// Wait for both the model and its interaction handlers before accepting input.
const loadingControls=[...document.querySelectorAll('button,input,select')];
loadingControls.forEach(control=>control.disabled=true);
function refreshIcons(){createIcons({icons});}
let viewer;
const mitralPoseButtons=[...document.querySelectorAll('[data-mitral-pose]')];
const frame=(c,s)=>{
  $('#phase-name').textContent=c.stage.name;$('#phase-note').textContent=c.note;$('#phase-percent').textContent=`${Math.round(s.phase*100)}% 的周期进度`;
  $('#phase').value=Math.min(999,Math.round(s.phase*1000));$('#phase-cursor').style.left=`${s.phase*100}%`;
  $('#av-state').textContent=c.avState;$('#av-state').classList.toggle('open',c.avState!=='关闭');
  $('#sl-state').textContent=c.semilunarState;$('#sl-state').classList.toggle('open',c.semilunarState!=='关闭');
  document.querySelectorAll('[data-phase]').forEach(b=>b.classList.toggle('current',Math.abs(+b.dataset.phase-(c.stage.from+c.stage.to)/2)<.001));
  if(!$('#mitral-tools').hidden)for(const button of mitralPoseButtons){
    const pressed=!s.playing&&Math.abs(c.phase-mitralInspectionPhases[button.dataset.mitralPose])<.0005;
    if(button.getAttribute('aria-pressed')!==String(pressed))button.setAttribute('aria-pressed',pressed);
  }
};
function updatePlay(){const playing=viewer.state.playing;$('#play').innerHTML=icon(playing?'pause':'play');$('#play').setAttribute('aria-label',playing?'暂停动画':'播放动画');refreshIcons();}
function renderList(){
  const q=$('#search').value.trim().toLowerCase();const groups=['Chambers','Valves','Great vessels','Internal anatomy','Coronary vessels'];
  $('#structure-list').innerHTML=groups.map(group=>{
    const rows=[...viewer.structures.values()].filter(s=>s.category===group&&`${s.name} ${s.englishName} ${s.latin} ${s.id}`.toLowerCase().includes(q));
    if(!rows.length)return'';return`<div class="structure-group"><h3>${categoryName(group)}<span>${rows.length}</span></h3>${rows.map(s=>`<div class="structure-row ${viewer.selected===s.id?'selected':''} ${s.hidden?'dimmed':''}" data-row="${escapeHTML(s.id)}"><button data-select="${escapeHTML(s.id)}"><span class="structure-dot" style="background:${/^#[0-9a-f]{6}$/i.test(s.color)?s.color:'#b77571'}"></span>${escapeHTML(s.name)}</button><button data-hide="${escapeHTML(s.id)}" class="visibility-button" aria-label="${s.hidden?'显示':'隐藏'} ${escapeHTML(s.name)}" title="${s.hidden?'显示':'隐藏'} ${escapeHTML(s.name)}">${icon(s.hidden?'eye-off':'eye')}</button></div>`).join('')}</div>`;
  }).join('')||'<p class="empty-result">没有找到匹配的结构。</p>';
  document.querySelectorAll('[data-select]').forEach(b=>b.onclick=()=>viewer.select(b.dataset.select));document.querySelectorAll('[data-hide]').forEach(b=>b.onclick=()=>viewer.hide(b.dataset.hide,true));refreshIcons();
}
function selection(s){
  setInspector(true);
  $('#highlight-selected').setAttribute('aria-pressed',viewer.state.highlight);
  if($('.inspector').dataset.structure!==s.id){$('.inspector').scrollTop=0;$('.inspector').dataset.structure=s.id;}
  const part=s.parts?.find(p=>p.node===viewer.selectedPart);$('#selected-category').textContent=categoryName(s.category);$('#selected-name').textContent=part?part.name[0].toUpperCase()+part.name.slice(1)+' · '+s.name:s.name;$('#selected-latin').textContent=s.latin||'';$('#selected-description').textContent=s.description;
  $('#selected-connection').textContent=s.connection;$('#selected-limit').textContent=(s.geometryEvidence==='reference_reconstruction'?'参考资料重建 · ':s.geometryEvidence==='source_intersection_repair'?'源交界修复 · ':s.geometryEvidence==='atlas_boundary_extraction'?'图谱边界 · ':s.geometryEvidence==='atlas_surface_region'?'图谱表面区域 · ':'源图谱 · ')+(s.limit||'源图谱几何；教学动画。');
  if(s.vascularRepair) $('#selected-limit').textContent='图谱交界修复 · 保留图谱的主要血管走行。'+(s.id.startsWith('heart.pv_')?'交界、分支切断端和壁厚包含人工重建。':'交界和壁厚包含人工重建。')+'重建尺寸并非供体实测值。';
  if(s.venoatrialRepair) $('#selected-limit').textContent='原心房交界修复 · 四条肺静脉均连接原左房内外轮廓。每处斜行过渡沿局部裁切轴延伸 2 mm，为人工建模。远端分支保留图谱走行及既有末端修复；这些尺寸并非供体实测值。';
  if(s.cavoatrialRepair) $('#selected-limit').textContent='原腔静脉交界修复 · 上、下腔静脉均连接原右房内外轮廓。4 mm 轴向过渡、下腔静脉外壁修正及下腔静脉瓣附着调整均为人工教学几何，并非供体实测值。';
  if(s.coronarySinusRefinement) $('#selected-limit').textContent=s.limit;
  if(s.id==='heart.coronary_sinus'&&viewer.state.ostialStudy) $('#selected-limit').textContent='未连接的心房壁 · 源开口与右房壁没有共同口缘。保留的房室边界接近此区域；独立配对的开口壁轮廓尚未配准。剖切仅检查既有表面，不添加组织。冠状窦瓣为代表性重建。';
  if(part?.limit) $('#selected-limit').textContent=part.limit;
  $('#selected-evidence').innerHTML=(s.evidenceRefs||[]).filter(url=>/^https:\/\//.test(url)).map((url,i)=>'<a href="'+escapeHTML(url)+'" target="_blank" rel="noreferrer">'+escapeHTML(zh(viewer.manifest.anatomyEvidence?.references.find(r=>r.url===url)?.title)||('解剖参考资料 '+(i+1)))+'</a>').join(' · ');
  $('#selection-controls').classList.remove('hidden');$('#opacity').value=Math.round(s.opacity*100);$('#opacity-value').textContent=`${Math.round(s.opacity*100)}%`;
  $('#hide-selected span').textContent=(part?s.hiddenParts?.has(part.node):s.hidden)?'显示':'隐藏';$('#leaflet-controls').innerHTML=s.parts?.length?'<span class=eyebrow>'+ (s.valveType?'瓣叶':s.id.startsWith('heart.pv_')?'静脉':'分段') +'</span><div>'+[{name:s.valveType?'全部瓣叶':s.id.startsWith('heart.pv_')?'全部静脉':'全部分段',node:''},...s.parts].map(p=>'<button data-part="'+escapeHTML(p.node)+'" aria-pressed="'+((viewer.selectedPart||'')===p.node)+'">'+escapeHTML(p.name)+'</button>').join('')+'</div>':'';$('#leaflet-controls').querySelectorAll('[data-part]').forEach(b=>b.onclick=()=>{
    const partNode=b.dataset.part||null;
    if(s.id==='heart.inferior_lv_veins'&&($('#study-view').value==='posterior-lv-detached'||partNode==='heart.inferior_lv_veins__2')){
      $('#study-view').value=({'heart.inferior_lv_veins__0':'posterior-lv-1','heart.inferior_lv_veins__1':'posterior-lv-2','heart.inferior_lv_veins__2':'posterior-lv-detached'})[partNode]||'posterior-veins';
      $('#study-view').dispatchEvent(new Event('change'));
    }
    viewer.select(s.id,partNode);
  });renderList();
}
function setInspector(open){$('.inspector').classList.toggle('drawer-open',open);$('#toggle-inspector').setAttribute('aria-expanded',open)}
function clearSelection(){viewer.selected=null;viewer.selectedPart=null;viewer.applyAppearance();$('#selected-category').textContent='完整心脏';$('#selected-name').textContent='一颗心脏，两套循环。';$('#selected-latin').textContent='心脏';$('#selected-description').textContent='点击心脏表面或左侧结构列表，了解相应结构的功能与连接关系。';$('#selection-controls').classList.add('hidden');renderList()}
function error(message){$('#loading').classList.remove('hidden');$('#loading').innerHTML=`<h2>无法显示心脏标本</h2><p></p><button onclick="location.reload()">重新载入</button>`;$('#loading p').textContent=message;}
try{
 viewer=new HeartViewer($('#viewport'),{frame,flowStatus:status=>{$('#flow-note').textContent=({complete:'脉冲表示前向血流；瓣膜关闭时，过瓣提示暂停。速度仅作示意。',partial:'血流提示沿可见血管段显示，隐藏分支不显示。速度仅作示意。',empty:'当前选择没有血流提示。请显示相连结构，或返回完整心脏。',exploded:'请恢复结构组合后查看血流。'})[status]},orientation:axes=>{for(const [name,p] of Object.entries(axes)){const g=document.querySelector(`[data-axis="${name}"]`);g.querySelector('line').setAttribute('x2',p.x);g.querySelector('line').setAttribute('y2',p.y);g.querySelector('text').setAttribute('x',p.x);g.querySelector('text').setAttribute('y',p.y);g.style.opacity=p.front?1:.35}},select:selection,visibility:()=>{renderList();if(viewer.selected)selection(viewer.structures.get(viewer.selected))},view:v=>{$('#view-name').textContent=viewName(v);$('#camera-view').value=v.startsWith('mitral-')?'free':v},error,loaded:m=>{$('#loading').classList.add('hidden');$('#study-view').disabled=false;$('#camera-view').disabled=false;$('#structure-count').textContent=m.structures.length;renderList();updatePlay();}});
 await viewer.load();
 if(document.getElementById('medical-asset-manifest')){const link=document.querySelector('.download-link');link.href=URL.createObjectURL(new Blob([JSON.stringify(viewer.manifest,null,2)],{type:'application/json'}));link.download='heart.asset.json';const refs=$('#anatomy-references-link');refs.href=URL.createObjectURL(new Blob([JSON.stringify(viewer.manifest.anatomyEvidence,null,2)],{type:'application/json'}));refs.download='anatomy-references.json';}
}catch(e){console.error(e);error(e.message);}
$('#toggle-inspector').onclick=()=>setInspector(!$('.inspector').classList.contains('drawer-open'));$('#close-inspector').onclick=()=>setInspector(false);
$('#about').onclick=()=>$('#guide').showModal();$('#close-guide').onclick=()=>$('#guide').close();$('#guide').onclick=e=>{if(e.target===$('#guide')&&(e.clientX<$('#guide').getBoundingClientRect().left||e.clientX>$('#guide').getBoundingClientRect().right))$('#guide').close()};
$('#search').oninput=renderList;$('#toggle-index').onclick=()=>$('.structure-panel').classList.toggle('collapsed');
$('#show-all').onclick=()=>{viewer.showAll();clearSelection();setInspector(false);viewer.setView('anterior');$('#study-view').value='whole';syncStudyNote();$('#opacity').value=100;$('#opacity-value').textContent='100%'};
$('#play').onclick=()=>{viewer.state.playing=!viewer.state.playing;updatePlay()};$('#bpm').oninput=e=>{viewer.state.bpm=+e.target.value;$('#bpm-display').textContent=e.target.value};$('#speed').onchange=e=>viewer.state.speed=+e.target.value;
function pauseAtPhase(phase){
  viewer.state.playing=false;
  viewer.state.phase=phase;
  frame(cycleState(phase),viewer.state);
  updatePlay();
}
$('#phase').oninput=e=>pauseAtPhase(+e.target.value/1000);
document.querySelectorAll('[data-phase]').forEach(button=>button.onclick=()=>pauseAtPhase(+button.dataset.phase));
document.querySelectorAll('[data-mitral-side]').forEach(button=>button.onclick=()=>viewer.setMitralSide(button.dataset.mitralSide));
for(const button of mitralPoseButtons)button.onclick=()=>pauseAtPhase(mitralInspectionPhases[button.dataset.mitralPose]);
$('#labels').onchange=e=>viewer.state.labels=e.target.checked;$('#flow-toggle').onchange=e=>{viewer.state.flow=e.target.checked;$('#flow-legend').classList.toggle('hidden',!viewer.state.flow&&viewer.state.mode!=='flow')};
$('#camera-view').onchange=e=>viewer.setView(e.target.value);$('#color-mode').onchange=e=>{viewer.state.colorMode=e.target.value;viewer.applyAppearance()};
$('#hide-selected').onclick=()=>viewer.hide(viewer.selected);$('#isolate-selected').onclick=()=>viewer.isolate(viewer.selected);$('#highlight-selected').onclick=()=>{viewer.state.highlight=!viewer.state.highlight;$('#highlight-selected').setAttribute('aria-pressed',viewer.state.highlight);viewer.applyAppearance()};
$('#opacity').oninput=e=>{viewer.setOpacity(viewer.selected,+e.target.value/100);$('#opacity-value').textContent=`${e.target.value}%`};
$('#zoom-in').onclick=()=>viewer.zoom(.87);$('#zoom-out').onclick=()=>viewer.zoom(1.15);$('#reset-view').onclick=()=>$('#study-view').value==='mitral'?viewer.setMitralSide(viewer.mitralSide):viewer.setView('anterior');
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{
  const mode=b.dataset.mode;viewer.setMode(mode);syncStudyNote();document.querySelectorAll('[data-mode]').forEach(x=>{x.classList.toggle('active',x===b);x.setAttribute('aria-pressed',x===b)});
  $('#mode-slider').classList.toggle('hidden',!['cutaway','exploded'].includes(mode));$('#mode-slider-label').textContent=mode==='cutaway'?(viewer.state.ostialStudy?'局部剖切深度':'剖切深度'):'分离距离';$('#section-range').value=mode==='cutaway'?viewer.state.cut*100:80;$('#section-value').textContent=`${$('#section-range').value}%`;
  $('#flow-legend').classList.toggle('hidden',mode!=='flow'&&!viewer.state.flow);
});
$('#section-range').oninput=e=>{const v=+e.target.value/100;if(viewer.state.mode==='cutaway')viewer.state.cut=v;else {viewer.state.explode=v;viewer.frameAnatomy();}$('#section-value').textContent=`${e.target.value}%`};
document.addEventListener('keydown',e=>{if(e.defaultPrevented||e.target.matches('input,select,textarea')||$('#guide').open)return;if(e.code==='Space'&&!e.target.closest('button,a')){e.preventDefault();$('#play').click()}if(e.key==='/'){e.preventDefault();$('#search').focus()}if(e.key==='Escape'){viewer.showAll();$('#study-view').value='whole';syncStudyNote();clearSelection();setInspector(false)}});
setInterval(()=>{if(viewer?.loaded){const d=viewer.diagnostics();$('#performance').textContent=`${d.fps} 帧/秒 · 实时三维`;$('#viewport canvas').dataset.diagnostics=JSON.stringify(d)}},2000);

function syncStudyNote(){const study=$('#study-view').value;$('#mitral-tools').hidden=study!=='mitral';$('#study-note').textContent=study==='coronary-atrial'?(viewer.state.mode==='cutaway'?'局部剖切 · 尚未连接':'心房壁尚未连接'):study==='coronary-sinus'?'心房壁尚未连接':['posterior-mcv','posterior-lv-1','posterior-lv-2'].includes(study)?'基于源图谱的交界':study==='posterior-veins'?'一条源分支连接未明':study==='posterior-lv-detached'?'源分支连接未明':'心脏 / 001';}
$('#study-view').onchange=e=>{viewer.studyView(e.target.value);syncStudyNote();if(e.target.value==='whole')clearSelection();setInspector(false);updatePlay();document.querySelectorAll('[data-mode]').forEach(b=>{b.classList.toggle('active',b.dataset.mode==='surface');b.setAttribute('aria-pressed',b.dataset.mode==='surface')});$('#flow-toggle').checked=false;$('#flow-legend').classList.add('hidden');$('#mode-slider').classList.add('hidden');};

if(viewer?.loaded)loadingControls.forEach(control=>control.disabled=false);

// Old specimen bookmarks now open the single anatomy atlas.
if(location.protocol!=='file:'){const url=new URL(location.href);if(url.searchParams.has('specimen')){url.searchParams.delete('specimen');history.replaceState(null,'',url);}}

import translations from './zh-CN.json' with {type:'json'};

// Translate presentation fields without changing source IDs, categories or evidence.
export const zh = text => translations[text] ?? text;
export const categoryName = category => ({Chambers:'心腔',Valves:'心脏瓣膜','Great vessels':'大血管','Internal anatomy':'内部解剖','Coronary vessels':'冠状血管'})[category] ?? category;
export const viewName = view => ({anterior:'前面观',posterior:'后面观',left:'左侧面观',right:'右侧面观',superior:'上面观',free:'自由视角','mitral-atrial':'二尖瓣 · 心房侧','mitral-ventricular':'二尖瓣 · 心室侧'})[view] ?? view;
export function localizeStructure(source) {
  return {...source, englishName:source.name, name:zh(source.name), shortName:zh(source.shortName || source.name),
    description:zh(source.description), connection:zh(source.connection), limit:zh(source.limit),
    parts:source.parts?.map(part=>({...part,name:zh(part.name),limit:zh(part.limit)}))};
}

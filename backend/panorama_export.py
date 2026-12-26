"""Standalone offline report, no network URLs or raw analysis payloads."""

import html
from panorama_data import dump
from panorama_stats import contains


def offline(data, view, f, details):
    rows = [
        {k: x.get(k) for k in ("day", "key", "station", "mode", "description", "cause", "status", "title")}
        for x in data["rows"]
        if details and x["kind"] == "issue" and not x["reason"] and contains(x, f)
    ]
    payload = dict(
        stations=[
            {
                k: x.get(k)
                for k in ("id", "name", "area", "n", "video", "visits", "density", "score", "rect", "grade")
            }
            for x in view["stations"]
        ],
        issues=rows,
        trend=view["trend"],
        big=view["big"],
    )
    return (
        """<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';script-src 'unsafe-inline'">
    <title>全景画像 · 离线版</title><style>body{font:16px/1.7 sans-serif;background:#eef3fa;color:#153051;margin:4%}
    h1{color:#07676a}section,details{background:white;padding:15px;margin:8px 0;border-radius:12px}
    progress{accent-color:teal;margin:0 16px}summary{cursor:pointer}input,select{padding:10px;max-width:100%}
    </style><h1>全景画像 · V"""
        + str(data["id"])
        + "</h1><p>"
        + html.escape(
            "、".join(data["months"])
            + " ｜ 截至 "
            + data["at"]
            + " ｜ "
            + (" / ".join(map(str, f.values())) or "全部授权范围")
            + " ｜ 检查量按"
            + data["rules"]["unit"]
        )
        + """</p>
    <section id="bars"></section><h3>站点画像 · 筛选不改变上述统计</h3>
    <select id="area"><option value="">全部片区</option></select> <input id="nameInput" placeholder="按站名查找">
    <p id="count"></p><div id="list"></div><script>
    const data="""
        + dump(payload).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
        + """;
    const el=(parent,tag,text)=>{const n=document.createElement(tag);n.textContent=text;parent.append(n);return n};
    function plot(title,items){el(bars,'b',title);let max=Math.max(1,...items.map(x=>x[1]||0));
    for(let [name,n] of items){let row=el(bars,'div',name);let bar=el(row,'progress','');bar.max=max;bar.value=n||0;el(row,'span',n??'无数据')}}
    plot('按月现场问题',data.trend.map(x=>[x.month,x.n]));plot('归因',Object.entries(data.big));
    for(let a of new Set(data.stations.map(x=>x.area)))el(area,'option',a);
    function render(){list.replaceChildren();let k=0;for(let s of data.stations){
    if((area.value&&s.area!==area.value)||!s.name.includes(nameInput.value))continue;k++;
    let row=el(list,'details','');el(row,'summary',s.name+' · '+s.area+' ｜现场 '+s.n+' / 检查量 '+s.visits+' ｜视频 '+s.video+' ｜综合分 '+(s.score?.toFixed(1)??'无样本'));
    for(let x of data.issues.filter(x=>x.station===s.id))el(row,'p',x.day+' #'+x.key.slice(1)+' '+x.title+' '+(x.cause||'视频')+' '+(x.description||'无描述'))}
    count.textContent=k+' 站'} area.onchange=nameInput.oninput=render;render()</script></html>"""
    )

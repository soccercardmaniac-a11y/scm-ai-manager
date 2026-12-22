export const people = ["Minh Anh","Đức Huy","Quang Nam"];
export const HOLD = 20000;
export const cards=[
 ["Lionel Messi","Topps Chrome · Golazo · FC Barcelona · SCM 9","messi",[612,344,186,335]],
 ["Lamine Yamal","Topps · Prodigy · FC Barcelona · SCM 10","yamal",[419,688,187,332]],
 ["Damian Lillard","Panini · First Steps · Portland · SCM 9.5","lillard",[418,345,188,333]],
 ["Cristiano Ronaldo","Topps Chrome · Real Madrid · SCM 8","ronaldo",[419,345,187,334]],
 ["Erling Haaland","Topps Chrome · Golazo · Manchester City · SCM 10","haaland",[419,3,187,332]],
 ["Bukayo Saka","Topps · UEFA Europa League · Arsenal · SCM 10","saka",[226,3,186,332]],
 ["Kylian Mbappé","Topps Merlin · Paris Saint-Germain · SCM 10","messi",[226,345,187,333]],
 ["Dennis Rodman","Panini · Chicago Bulls · SCM 9.5","lillard",[226,345,187,333]],
 ["Noah Darvich","Topps Merlin · Autograph · FC Barcelona · SCM 10","saka",[418,3,187,332]],
 ["Heung-min Son","Panini Prizm · Tottenham · SCM 9","ronaldo",[419,3,187,332]]
].map(([name,info,picture,crop])=>({name,info,image:"/"+picture+".webp",crop,sport:picture==="lillard"?"Bóng rổ":"Bóng đá"}));
export const store = "https://scmhobbystore.com";
export const products = [
 {name:"SCM SLABAY BOX 2025/26",image:"/box.webp",link:store+"/scm-slabay-box-2025-26",sport:"Hộp thẻ",info:"SCM Hobby Store · Hộp thẻ"},
 {name:"DAKA FC Barcelona Final Whistle Box W 2025/26",image:"/daka.jpeg",link:store+"/daka-fc-barcelona-final-whistle-box-w-2025-26",sport:"Bóng đá",info:"DAKA · FC Barcelona · 2025/26"}
];
export const current = l => l.bids[0]?.price ?? l.start;
export const minimum = l => l.bids.length ? current(l)+l.step : l.start;
export const shipping = (l,method) => method==="ship" && current(l)<500000 ? 20000 : 0;
export const due = l => Math.max(0,current(l)-HOLD);
export const totals = (s,actor) => ({
 free:s.users[actor],
 held:s.lots.filter(l=>l.status==="open" && l.entries[actor]).length*HOLD,
 waiting:s.requests.filter(r=>r.actor===actor && ["pending","approved"].includes(r.status)).reduce((a,b)=>a+b.amount,0)
});
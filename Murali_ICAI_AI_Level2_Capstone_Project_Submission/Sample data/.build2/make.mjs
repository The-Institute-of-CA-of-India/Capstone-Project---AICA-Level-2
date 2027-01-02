import fs from 'node:fs'
import {createRequire} from 'node:module'
import {pathToFileURL} from 'node:url'
const {FileBlob,SpreadsheetFile}=await import(pathToFileURL(createRequire(import.meta.url).resolve('@oai/artifact-tool',{paths:[process.argv[2]]})))
const out='Sample Set 2/'
function change(v){
 if(typeof v!='string')return v
 return v.replace(/\b([SC])0(\d\d)\b/g,'$14$2').replace(/(SI|BILL)-1/g,'$1-7').replaceAll('Sample Street','Willow Avenue').replaceAll('Test Nagar','Lake Nagar').replaceAll('Test Person','Demo Employee').replaceAll('50,000','100,000').replaceAll('230,000','460,000').replaceAll('180,000','360,000')
}
for(let dir of ['MigrateSure','Oracle segmented COA']){
 for(let rel of fs.readdirSync(dir,{recursive:true})){
 let f=dir+'/'+rel,g=out+f
 if(!fs.statSync(f).isFile()||rel.includes('Sample outputs'))continue
 fs.mkdirSync(g.slice(0,g.lastIndexOf('\\')),{recursive:true})
 let type=rel.split('\\').at(-1)[0],oracle=dir.startsWith('O')
 function edit(v,i,j,row){
 if(!i)return v
 if(!oracle&&type=='1'&&j==1&&v)return 'Nova '+v
 if(!oracle&&'45'.includes(type)&&j==4&&+v>0)return +v+2500+(type=='4'&&rel.startsWith('B')&&i==1?2500:0)
 if(!oracle&&type=='2'&&j>=3&&+v&&row[1]?.startsWith('Sundry'))return +v+100000
 if(oracle&&type=='1'&&j>=3)return v*2
 return oracle && typeof v=='string'?change(v).replaceAll('HDFC Bank','Axis Bank'):change(v)
 }
 if(f.endsWith('.csv')){
 let s=fs.readFileSync(f,'utf8').split('\n').map((l,i)=>{if(!l.trim())return l;let r=l.replace(/\r$/,'').split(',');return r.map((v,j)=>edit(v,i,j,r)).join(',')}).join('\r\n')
 fs.writeFileSync(g,s);continue
 }
 if(type=='6'||oracle&&'34'.includes(type)){fs.copyFileSync(f,g);continue}
 let b=await SpreadsheetFile.importXlsx(await FileBlob.load(f)),w=b.worksheets.getItemAt(0),r=w.getUsedRange()
 r.values.forEach((row,i)=>row.forEach((v,j)=>{let a=edit(v,i,j,row);if(a!==v)w.getCell(i,j).values=[[a]]}))
 await (await SpreadsheetFile.exportXlsx(b)).save(g)
 }
}


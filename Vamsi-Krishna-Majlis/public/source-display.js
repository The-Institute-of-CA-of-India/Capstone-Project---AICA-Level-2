// Presentation only: conservative Latin-script sentences, not language identification.
// Never lift English words/figures out of an Arabic sentence and lose its context.
export function recognisedEnglishText(source) {
  let omitted=false;const result=[];
  for(const unit of source.match(/.+?(?:[.!?؟](?=\s|$)|(?=\n|$))/gu)||[]){
    const text=unit.trim();if(!text)continue;
    const letters=text.match(/\p{Letter}/gu)||[];
    const latin=letters.length>0&&letters.every(letter=>/\p{Script_Extensions=Latin}/u.test(letter));
    if(!latin){omitted=true;continue;}
    if(result.length)result.push(omitted?'…':'');result.push(text);omitted=false;
  }
  return result.filter(Boolean).join('\n');
}

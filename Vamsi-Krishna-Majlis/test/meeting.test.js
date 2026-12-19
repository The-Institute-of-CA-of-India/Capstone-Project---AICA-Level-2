import {test} from 'node:test';
import assert from 'node:assert/strict';
import {MeetingTranscript,transcriptText,localDraft,validateDraft,minutesText,rtfDocument,MAX_TRANSCRIPT_CHARS} from '../public/meeting.js';
import {transcriptionOptions,translateText,validateEntries} from '../meeting-ai.js';
const entry=(id,text,source='')=>({id,at:'2026-11-02T10:00:00.000Z',text,source});
test('complete chronological transcript outlives the eight-caption display window',()=>{
 const t=new MeetingTranscript();for(let i=1;i<=20;i++)t.add(`English caption ${i}`,{at:`2026-11-02T10:00:${String(i).padStart(2,'0')}.000Z`,origin:'demo'});
 const text=transcriptText(t.entries,{title:'Finance meeting',zone:'Asia/Riyadh'});assert.match(text,/English caption 1\n/);assert.match(text,/English caption 20/);assert.match(text,/T0020/);assert.match(text,/SCRIPTED DEMO/);assert.equal(t.entries.length,20);t.clear();assert.equal(t.entries.length,0);assert.equal(t.characters,0);
});
test('memory limit fails explicitly without dropping earlier transcript entries',()=>{
 const t=new MeetingTranscript();t.add('x'.repeat(MAX_TRANSCRIPT_CHARS));assert.throws(()=>t.add('one more'),/memory limit/);assert.equal(t.entries.length,1);
});
test('local outline quotes actual transcript and does not invent owners, deadlines or conclusions',()=>{
 const entries=[entry('T0001','Revenue is 2.4 million KWD, not USD.'),entry('T0002','Action: please prepare the cash flow report.'),entry('T0003','We decided to postpone the vote.')];
 const draft=localDraft(entries);assert.equal(draft.figures[0].quote,entries[0].text);assert.equal(draft.actions[0].owner,'To be confirmed');assert.equal(draft.actions[0].deadline,'To be confirmed');assert.equal(draft.conclusions.length,0);assert.equal(draft.decisions[0].reference,'T0003');
 const minutes=minutesText(draft,{title:'Review',attendees:'User-supplied attendee',zone:'Asia/Riyadh'},entries[0].at);assert.match(minutes,/DRAFT MINUTES/);assert.match(minutes,/User-supplied/);assert.match(minutes,/T0002/);
});
test('draft validation rejects unknown references, fabricated quotes and invented numerical facts',()=>{
 const entries=[entry('T0001','Revenue is 12 percent. Sara will send the report.')];
 const result=validateDraft({figures:[{text:'Revenue is 99 percent.',reference:'T0001',quote:'Revenue is 12 percent.'},{text:'12 percent',reference:'T9999',quote:'12 percent'},{text:'Revenue is 12 percent.',reference:'T0001',quote:'Revenue is 12 percent.'}],decisions:[{text:'Approved',reference:'T0001',quote:'Everyone approved'}],actions:[{text:'Sara will send the report.',reference:'T0001',quote:entries[0].text,owner:'Made-up owner',deadline:'Friday'}]},entries);
 assert.equal(result.rejected,3);assert.equal(result.draft.figures.length,1);assert.equal(result.draft.decisions.length,0);assert.equal(result.draft.actions[0].owner,'To be confirmed');assert.equal(result.draft.actions[0].deadline,'To be confirmed');
});
test('bilingual options avoid forcing Arabic; English is passed through with zero text API calls',async()=>{
 assert.deepEqual(transcriptionOptions().languages,['ar','en']);assert.ok(!('language' in transcriptionOptions()));assert.ok(transcriptionOptions().keywords.includes('EBITDA'));
 let calls=0;const source='EBITDA is 2.4 million KWD, not USD.';const result=await translateText(source,{},async()=>{calls++;});assert.equal(result.text,source);assert.equal(calls,0);
});
test('mixed Arabic-English uses text translation with explicit financial/negation constraints',async()=>{
 let request;const result=await translateText('راجع الـ cash flow، مو دولار.',{apiKey:'fake-only'},async(url,options)=>{request=JSON.parse(options.body);return new Response(JSON.stringify({choices:[{finish_reason:'stop',message:{content:'Review the cash flow, not dollars.'}}]}));});assert.match(result.text,/not dollars/);assert.match(request.messages[0].content,/negations/);assert.ok(request.messages[1].content.includes('cash flow'));
});
test('transcript request validation rejects duplicates and malformed sources',()=>{
 assert.throws(()=>validateEntries([entry('T0001','a'),entry('T0001','b')]));assert.throws(()=>validateEntries([{...entry('T0001','a'),source:{}}]));assert.throws(()=>validateEntries([]));assert.equal(validateEntries([entry('T0001','ok')]).length,1);
});
test('Word-compatible RTF escapes control characters and retains Unicode names',()=>{
 const value=rtfDocument('Name: سارة\n{not a command} \\');assert.match(value,/^\{\\rtf1/);assert.ok(value.includes('\\{not a command\\}'));assert.ok(value.includes('\\u'));assert.ok(value.includes('\\par'));
});
test('translation with inconsistent explicit digits is withheld instead of inventing a financial amount',async()=>{
 const result=await translateText('الإيرادات 12 بالمية.',{apiKey:'fake'},async()=>new Response(JSON.stringify({choices:[{finish_reason:'stop',message:{content:'Revenue increased 99 percent.'}}]})));
 assert.match(result.text,/Unclear/);assert.ok(!result.text.includes('99'));
});
test('local extraction uses only explicitly written action owners and relative deadlines',()=>{
 const result=localDraft([entry('T0001','Action: Sara will prepare the cash flow report by Thursday.'),entry('T0002','Action: We will prepare a report.')]);
 assert.equal(result.actions[0].owner,'Sara');assert.equal(result.actions[0].deadline,'Thursday');assert.equal(result.actions[0].status,'To be confirmed');assert.equal(result.actions[1].owner,'To be confirmed');
});

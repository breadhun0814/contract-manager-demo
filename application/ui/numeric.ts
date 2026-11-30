export const numericLabels = {date:'날짜', amount:'금액', other:'그 외 숫자'};
export type NumericKind = keyof typeof numericLabels;

const digits=String.raw`\d+(?:[.,]\d+)*`;
const signed=String.raw`(?:[+\-−－＋﹣–—]\s*)?`;
const amountBody=String.raw`${digits}(?:\s*[억만천백십](?:\s*${digits})?){0,4}`;
const amount=String.raw`(?:${signed}${amountBody}\s*원|${signed}[₩￦]\s*${signed}${amountBody}(?:\s*원)?)`;
const pattern=new RegExp(
  String.raw`\d{4}\s*년\s*\d{1,2}\s*월\s*\d{1,2}\s*일|\(\s*${amount}\s*\)|（\s*${amount}\s*）|${amount}|`
  +String.raw`${signed}\d+(?:[.,:/–-]\d+)*(?:\s*(?:년|월|일|시|분|%))?`, 'g');

export function numericSegments(text:string) {
  const parts:{text:string; numeric:boolean}[]=[];
  let end=0;
  for(const match of text.matchAll(pattern)) {
    if(match.index>end) parts.push({text:text.slice(end,match.index),numeric:false});
    parts.push({text:match[0],numeric:true});
    end=match.index+match[0].length;
  }
  if(end<text.length) parts.push({text:text.slice(end),numeric:false});
  return parts;
}

export function numericValues(text:string) {
  return [...text.matchAll(pattern)].map(match=>match[0].replace(/\s+/g,''));
}

export function numericKind(value:string):NumericKind {
  const compact=value.replace(/\s+/g,'');
  if(/^(?:\d{4}년\d{1,2}월\d{1,2}일|\d{4}[-./]\d{1,2}[-./]\d{1,2})$/.test(compact)) return 'date';
  return /[₩￦]|원[)）]?$/.test(compact)?'amount':'other';
}

export function numericChanges(original:string, corrected:string) {
  const originalValues=numericValues(original), values=numericValues(corrected);
  return (Object.keys(numericLabels) as NumericKind[]).flatMap(kind=>{
    const before=originalValues.filter(value=>numericKind(value)===kind);
    const after=values.filter(value=>numericKind(value)===kind);
    return before.length!==after.length||before.some((value,index)=>value!==after[index])
      ? [{kind,before,after}] : [];
  });
}

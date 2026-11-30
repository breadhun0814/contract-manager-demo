import assert from 'node:assert/strict';
import {numericChanges,numericKind,numericSegments,numericValues} from '../ui/numeric.ts';

const cases=[
  ['날짜·복합 금액', '2030년 2월 13일까지 1억 2,500만 원 납부', ['2030년2월13일','1억2,500만원']],
  ['숫자 날짜', '2030-02-03까지 120,000원 납부', ['2030-02-03','120,000원']],
  ['음수 금액', '차액 -50,000원', ['-50,000원']],
  ['수학 음수', '차액 −50,000원', ['−50,000원']],
  ['양수 금액', '증액 +50,000원', ['+50,000원']],
  ['음수 비율', '변동률 -1.5%', ['-1.5%']],
  ['원화 기호', '총액 ₩125,000', ['₩125,000']],
  ['원화와 음수', '차액 ₩-125,000', ['₩-125,000']],
  ['음수와 원화', '차액 -₩125,000', ['-₩125,000']],
  ['괄호 금액', '조정액 (50,000원)', ['(50,000원)']],
  ['전각 괄호 금액', '조정액 （50,000원）', ['（50,000원）']],
  ['짧은 대시', '차액 –50,000원', ['–50,000원']],
  ['긴 대시', '차액 —50,000원', ['—50,000원']],
  ['작은 음수', '차액 ﹣50,000원', ['﹣50,000원']],
  ['시간·전화', '09:30 / 연락 02-1234-5678', ['09:30','02-1234-5678']],
  ['문자 보존', '가상 원문에는 숫자가 없습니다.', []],
];
for(const [name,text,expected] of cases) {
  assert.deepEqual(numericValues(text),expected,name);
  assert.equal(numericSegments(text).map(part=>part.text).join(''),text,name+' 원문 보존');
}
assert.deepEqual(numericChanges('50,000원','-50,000원'),
  [{kind:'amount',before:['50,000원'],after:['-50,000원']}]);
assert.deepEqual(numericChanges('1.5%','-1.5%'),
  [{kind:'other',before:['1.5%'],after:['-1.5%']}]);
assert.deepEqual(numericChanges('2030년 2월 13일 1억 2,500만 원','2030년2월13일 1억2,500만원'),[]);
assert.deepEqual(numericChanges('125,000원','(125,000원)'),
  [{kind:'amount',before:['125,000원'],after:['(125,000원)']}]);
assert.equal(numericKind('₩125,000'),'amount');
assert.equal(numericKind('(125,000원)'),'amount');
assert.equal(numericKind('2030년 2월 13일'),'date');
assert.equal(numericKind('-1.5%'),'other');
console.log(`PASS: ${cases.length} numeric extraction/source-preservation cases and 8 comparison/category checks.`);

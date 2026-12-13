// The language of the [[lang]] blocks (stack_multilang::languages_used and pick_lang, audit 2026-12-12 F14): no runtime needed.
import assert from 'node:assert/strict';
import test from 'node:test';
import {languagesUsed, pickLanguage} from '../../_extensions/ctm-stack/native/author-compiler.mjs';

test('the languages of a text are the codes of its lang blocks, in the order of their first use', () => {
  assert.deepEqual(languagesUsed('[[lang code="fi"]]a[[/lang]][[lang code="other"]]b[[/lang]]'), ['fi', 'other']);
  assert.deepEqual(languagesUsed('[[lang code="sv, FI-fi"]]a[[/lang]][[lang code="sv"]]b[[/lang]]'), ['sv', 'fi_fi']);
  assert.deepEqual(languagesUsed('[[if test="true"]][[lang code="de"]]a[[lang code="nb"]]b[[/lang]][[/lang]][[/if]]'), ['de', 'nb']);
  assert.deepEqual(languagesUsed('no blocks {@x@}'), []);
  assert.deepEqual(languagesUsed('[[escape]][[lang code="fi"]][[/escape]]'), []);
  assert.deepEqual(languagesUsed(''), []);
  assert.deepEqual(languagesUsed(undefined), []);
});

test('the language is the learner\'s if the text uses it, otherwise other, otherwise the first one used', () => {
  assert.equal(pickLanguage(['fi', 'other'], 'en'), 'other');
  assert.equal(pickLanguage(['fi', 'sv'], 'en'), 'fi');
  assert.equal(pickLanguage(['fi', 'sv'], 'sv'), 'sv');
  assert.equal(pickLanguage(['fi', 'other', 'sv'], 'sv'), 'sv');
  assert.equal(pickLanguage(['en', 'fi'], 'en'), 'en');
  assert.equal(pickLanguage(['en', 'fi'], 'fi-FI'), 'fi');          // a locale of a language that the text uses
  assert.equal(pickLanguage(['fi_fi', 'en'], 'fi-FI'), 'fi_fi');     // the locale itself first
  assert.equal(pickLanguage(['fi', 'sv'], 'nb'), 'fi');
  assert.equal(pickLanguage(['fi', 'sv'], undefined), 'fi');
  assert.equal(pickLanguage(['en', 'fi'], undefined), 'en');
  assert.equal(pickLanguage(['fi', 'en'], 'EN'), 'en');
  assert.equal(pickLanguage(['fi', 'sv'], 'sv_SE_x'), 'sv');          // a tag loses its last subtag until one of the languages of the text is left
  assert.equal(pickLanguage(['zh', 'en'], 'zh-Hant-TW'), 'zh');       // zh_hant_tw, then zh_hant, then zh
  assert.equal(pickLanguage(['zh_hant', 'zh', 'en'], 'zh-Hant-TW'), 'zh_hant');
  assert.equal(pickLanguage(['zh', 'zh_tw', 'en'], 'zh-Hant-TW'), 'zh');
  assert.equal(pickLanguage(['zh_hant_tw', 'zh', 'en'], 'zh-Hant-TW'), 'zh_hant_tw');
  assert.equal(pickLanguage(['fi', 'en', 'other'], 'zh-Hant-TW'), 'other');
});

test('Moodle\'s code for Norwegian Bokmal is no: a page in nb or nn takes the no blocks, a page in no takes the nb blocks, before other', () => {
  assert.equal(pickLanguage(['fi', 'no', 'other'], 'nb'), 'no');
  assert.equal(pickLanguage(['fi', 'no', 'other'], 'nb_no'), 'no');
  assert.equal(pickLanguage(['fi', 'no', 'other'], 'nn'), 'no');
  assert.equal(pickLanguage(['fi', 'nb', 'other'], 'no'), 'nb');
  assert.equal(pickLanguage(['fi', 'nb', 'other'], 'no_no'), 'nb');
  assert.equal(pickLanguage(['no', 'nn'], 'nn'), 'nn');              // the page's own variety first
  assert.equal(pickLanguage(['no', 'nb'], 'nb'), 'nb');
  assert.equal(pickLanguage(['fi', 'nn', 'other'], 'nb'), 'other');  // nn is not nb: no alias between the two
  assert.equal(pickLanguage(['fi', 'sv', 'no'], 'sv'), 'sv');
  assert.equal(pickLanguage(['fi', 'sv', 'no'], 'de'), 'fi');
});

// The text of a question as it is shown (compile-question.mjs unsafeShownTex): the tags and the comments of the HTML are not text that the page typesets, so a
// writing or defining TeX command that the values of the question join is found across them. No runtime needed.
import assert from 'node:assert/strict';
import test from 'node:test';
import {unsafeShownTex} from '../../_extensions/ctm-stack/native/compile-question.mjs';

test('a command across a comment or a tag is found, a command that is not one is not', () => {
  assert.equal(unsafeShownTex('\\(\\hr<!--- stack_todo --->ef{javascript:1}{x}\\)'), '\\href');
  assert.equal(unsafeShownTex('<p>\\(\\sty<b></b>le{background:red}{x}\\)</p>'), '\\style');
  assert.equal(unsafeShownTex('\\(\\def\\a{b}\\)'), '\\def');
  assert.equal(unsafeShownTex('\\(\\hr<!-- a > b -->ef{javascript:1}{x}\\)'), '\\href');          // a comment that holds a >
  assert.equal(unsafeShownTex('<a href="https://example.org/\\href">x</a>'), null);          // an attribute is not text
  assert.equal(unsafeShownTex('\\(\\text{href}\\) \\(\\hbar\\)'), null);
  assert.equal(unsafeShownTex(undefined), null);
  assert.equal(unsafeShownTex(''), null);
});

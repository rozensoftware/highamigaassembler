const assert = require('node:assert/strict');
const test = require('node:test');
const grammar = require('../syntaxes/highamigassembler.tmLanguage.json');
const theme = require('../themes/highamigassembler-color-theme.json');

test('procedure declarations scope the keyword and name separately', () => {
    const pattern = grammar.repository['function-definitions'].patterns[0];
    const regex = new RegExp(pattern.match);
    for (const source of ['proc main()', 'inline proc main()', 'inline native proc main()']) {
        const match = regex.exec(source);
        assert.ok(match, source);
        assert.equal(match[1], 'proc');
        assert.equal(pattern.captures[1].name, 'keyword.declaration.proc.highamigassembler');
        assert.equal(match[2], 'main');
        assert.equal(pattern.captures[2].name, 'entity.name.function.highamigassembler');
    }
    assert.ok(theme.tokenColors.some(rule =>
        rule.scope.includes('keyword.declaration.proc.highamigassembler') &&
        rule.settings.foreground
    ));
});

test('function and interrupt declaration names retain their scope', () => {
    const pattern = grammar.repository['function-definitions'].patterns[0];
    const regex = new RegExp(pattern.match);
    for (const source of ['func example()', 'interrupt example()']) {
        const match = regex.exec(source);
        assert.ok(match, source);
        assert.equal(match[2], 'example');
        assert.equal(pattern.captures[2].name, 'entity.name.function.highamigassembler');
    }
});

test('asset import kinds are scoped and colored', () => {
    const pattern = grammar.repository['import-directive'].patterns[0];
    const regex = new RegExp(pattern.begin);
    for (const kind of ['sound', 'music', 'sprite', 'tilemap', 'palette', 'font', 'atlas']) {
        const match = regex.exec(`#import ${kind} "asset" as item;`);
        assert.ok(match, kind);
        assert.equal(match[2], kind);
        assert.equal(pattern.beginCaptures['2'].name, 'support.type.import-kind.highamigassembler');
    }
    assert.ok(theme.tokenColors.some(rule =>
        rule.scope.includes('support.type.import-kind.highamigassembler') &&
        rule.settings.foreground
    ));
});

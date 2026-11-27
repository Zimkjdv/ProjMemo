const { test, expect, language, submit } = require('./fixtures.cjs');

for (const scenario of [
  { lang: 'zh-Hant', enabled: true, width: 1280, history: '備註歷程', settings: '備註歷程設定', back: '返回備註', cleanup: '清理舊版本' },
  { lang: 'en', enabled: false, width: 900, history: 'Note history', settings: 'Note history settings', back: 'Back to note', cleanup: 'Clear older versions' },
]) {
  test.describe(scenario.lang, () => {
    test.use({ javaScriptEnabled: scenario.enabled, viewport: { width: scenario.width, height: 900 } });

    test('opt in, edit, compare, restore and clean up a note', async ({ page, appURL }) => {
      await language(page, appURL, scenario.lang);
      await page.goto(appURL + '/projects/1?note_id=55#note-55');
      const note = page.locator('#note-55');
      const menu = note.locator('.item-actions > summary');
      await menu.click();
      await note.getByRole('link', { name: scenario.history, exact: true }).click();
      await expect(page.locator('.note-history-versions')).toHaveCount(0);
      await page.getByRole('link', { name: scenario.settings, exact: true }).first().click();

      const settings = page.locator('main form[action="/settings/note-history"]');
      const enabled = settings.locator('[name="note_history_enabled"]');
      await expect(enabled).not.toBeChecked();
      await enabled.check();
      await settings.locator('[name="acknowledged"]').check();
      await settings.locator('[name="note_history_keep"]').fill('1');
      await submit(settings);
      await expect(enabled).toBeChecked();
      await expect(page).toHaveURL(/\/settings\/note-history\?notice=saved$/);

      await page.goto(appURL + '/note-history/55');
      await page.getByRole('link', { name: scenario.back, exact: true }).click();
      await menu.click();
      const edit = note.locator('form[action="/notes/55/edit"]');
      await edit.locator('[name="title"]').fill('Changed in browser');
      await edit.locator('[name="content_markdown"]').fill('New Markdown body');
      await edit.locator('button[type="submit"]:not([formaction])').click();
      await expect(note.getByRole('heading')).toHaveText('Changed in browser');

      await menu.click();
      await note.getByRole('link', { name: scenario.history, exact: true }).click();
      const versions = page.locator('.note-history-versions li');
      await expect(versions).toHaveCount(1);
      await versions.first().getByRole('link').click();
      const comparison = page.locator('#history-comparison');
      await expect(comparison.locator('pre')).toContainText('-New Markdown body');
      await expect(comparison.locator('pre')).toContainText('+備註 54');
      expect(await page.locator('body').evaluate(body => body.scrollWidth <= innerWidth)).toBe(true);

      const restore = comparison.locator('form');
      await restore.locator('[name="confirmed"]').check();
      await submit(restore);
      await expect(versions).toHaveCount(2);
      await expect(versions.first()).toContainText('Changed in browser');
      await page.locator('summary').getByText(scenario.cleanup, { exact: true }).click();
      const cleanup = page.locator('form[action$="/cleanup"]').filter({ has: page.locator('[value="older"]') });
      await cleanup.locator('[name="confirmed"]').check();
      await submit(cleanup);
      await expect(versions).toHaveCount(1);
      await page.getByRole('link', { name: scenario.back, exact: true }).click();
      await expect(note.getByRole('heading')).toHaveText('Fixture note 54');
      await expect(note.locator('.markdown-body')).toContainText('備註 54');
    });
  });
}

const { test, expect, language, submit } = require('./fixtures.cjs');

async function expectDeepNote(page) {
  await expect(page).toHaveURL(/\/projects\/1\?note_id=1#note-1$/);
  await expect(page.locator('#project-notes')).toHaveAttribute('data-notes-page', '3');
  const note = page.locator('#note-1:target');
  await expect(note.getByRole('heading')).toHaveText('Fixture note 00');
  await expect(note.locator('.markdown-body')).toBeVisible();
  await expect.poll(() => note.evaluate(element => {
    const bounds = element.getBoundingClientRect();
    return bounds.top >= document.querySelector('.content-navigation').getBoundingClientRect().bottom - 2 &&
      bounds.top < innerHeight;
  })).toBe(true);
}

for (const lang of ['zh-Hant', 'en']) {
  test(`${lang}: search card opens the matched note on a deep page`, async ({ page, appURL }) => {
    await language(page, appURL, lang);
    await page.evaluate(() => localStorage.setItem('projmemo.detailView', 'list'));
    await page.goto(appURL + '/?view=cards&search_scope=all&q=Fixture+note+00');
    await expect(page.locator('.project-card-content')).toHaveAttribute('href', '/projects/1');
    await page.locator('.project-note-match').press('Enter');
    await expectDeepNote(page);
    await expect(page.locator('#project-content')).toHaveAttribute('data-view', 'list');
    const target = page.locator('#note-1 .note-content');
    await target.locator('summary').click();
    await expect(target).not.toHaveAttribute('open');
    await page.locator('#project-notes [data-note-page][href*="notes_page=2&"]').click();
    await expect(page.locator('#project-notes')).toHaveAttribute('data-notes-page', '2');
    await expect(page).toHaveURL(url => !url.searchParams.has('note_id') && url.hash === '#project-notes');
  });

  test(`${lang}: handover filter keeps the latest locally loaded notes and view`, async ({ page, appURL }) => {
    await language(page, appURL, lang);
    await page.goto(appURL + '/projects/1');
    const notes = page.locator('#project-notes');
    const handover = page.locator('.checklist-filters');
    for (const [size, view] of [['10', 'list'], ['20', 'cards'], ['50', 'list']]) {
      await page.locator(`[data-detail-view="${view}"]`).click();
      const pager = notes.locator('[data-note-page-size]').first();
      await pager.locator('[name="notes_size"]').selectOption(size);
      await submit(pager);
      await expect(notes).toHaveAttribute('data-notes-size', size);
      await notes.locator('[data-note-page]').first().click();
      await expect(notes).toHaveAttribute('data-notes-page', '2');

      if (size === '10') {
        await page.locator('#important-links .add-form > summary').click();
        const draft = page.locator('#important-links .add-form input[name="title"]');
        await draft.fill('Keep this unsaved URL');
        await handover.locator('a').last().click();
        await page.locator('#draft-leave-dialog [data-stay-page]').click();
        await expect(draft).toHaveValue('Keep this unsaved URL');
        await expect(notes).toHaveAttribute('data-notes-page', '2');
        await handover.locator('a').last().click();
        await page.locator('#draft-leave-dialog [data-leave-page]').click();
      } else {
        await handover.locator('a').last().click();
      }

      for (const filter of ['pending', null]) {
        if (filter === null) await handover.locator('a').first().click();
        await expect(page).toHaveURL(url => url.hash === '#handover' &&
          url.searchParams.get('checklist') === filter &&
          url.searchParams.get('notes_page') === '2' &&
          url.searchParams.get('notes_size') === size &&
          url.searchParams.get('detail_view') === view);
        await expect(notes).toHaveAttribute('data-notes-page', '2');
        await expect(notes).toHaveAttribute('data-notes-size', size);
        await expect(page.locator('#project-content')).toHaveAttribute('data-view', view);
      }
    }
  });

  test(`${lang}: combined content filters, views, preferences and progress`, async ({ page, appURL }) => {
    await language(page, appURL, lang);
    await page.goto(appURL + '/projects/1/edit');
    const editor = page.locator('#project-editor');
    await editor.locator('#project-owner').fill('Fixture team');
    await editor.locator('#project-owner').press('Enter');
    await editor.locator('#project-tags').fill('R10');
    await editor.locator('#project-tags').press('Enter');
    await submit(editor);
    await page.goto(appURL + '/projects/1');
    await page.locator('#handover .add-form > summary').click();
    const checklist = page.locator('#handover .add-form form');
    await checklist.locator('[name="title"]').fill('Pending browser transfer');
    await submit(checklist);
    await page.goto(appURL + '/');
    let form = page.locator('.search-filter-bar');
    await form.locator('[name="q"]').fill('備註 3');
    await form.locator('[name="search_scope"]').selectOption('all');
    await form.locator('.advanced-search > summary').click();
    await form.locator('[name="owner"]').fill('Fixture team');
    await form.locator('[name="tag"]').fill('R10');
    await form.locator('[name="handover"]').selectOption('pending');
    await form.locator('button[type="submit"]').click();
    await expect(page.locator('.project-card')).toHaveCount(1);
    await expect(page.locator('.handover-progress progress')).toHaveAttribute('max', '1');
    await page.locator('.view-switch a').last().click();
    await expect(page.locator('.project-list-row')).toHaveCount(1);
    await expect(page).toHaveURL(/search_scope=all/);
    await expect(page).toHaveURL(/owner=Fixture\+team/);
    // A rendered table precedes deferred preference persistence. Verify the
    // actual stored view before starting a new navigation that could abort it.
    await expect.poll(() => page.evaluate(() => JSON.parse(localStorage.getItem('projmemo.listPreferences.v1')).view)).toBe('list');
    // Bare home restores new applied filters; explicit blanks/reset remain authoritative.
    await page.goto(appURL + '/');
    await expect(page.locator('[name="tag"]')).toHaveValue('R10');
    await expect(page.locator('.project-list-row')).toHaveCount(1);
    for (const width of [1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 1000 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
      await expect(page.locator('.search-filter-bar')).toHaveCSS('display', 'block');
      const outer = await page.locator('.search-filter-bar').boundingBox();
      const advanced = await page.locator('.advanced-search').boundingBox();
      expect(advanced.width).toBeGreaterThan(outer.width - 50);
    }
    await page.setViewportSize({ width: 1440, height: 1000 });
    await page.keyboard.press('Control+Home');
    await page.screenshot({ path: test.info().outputPath('search-filters.png'), fullPage: true });
    await page.locator('.project-list-progress > a').click();
    await expect(page).toHaveURL(/checklist=pending/);
    await expect(page.locator('#handover .checklist-item')).toHaveCount(1);
    await page.locator('#handover .check-button').click();
    await expect(page).toHaveURL(/checklist=pending/);
    await expect(page.locator('#handover .checklist-item')).toHaveCount(0);
    await expect(page.locator('#handover progress')).toHaveAttribute('value', '1');
    await page.goto(appURL + '/?owner=&tag=&handover=&search_scope=basic&q=');
    await expect(page.locator('[name="q"]')).toHaveValue('');
    await expect(page.locator('[name="tag"]')).toHaveValue('');
    await page.locator('[data-reset-list-preferences]').click();
    await expect(page).toHaveURL(/view=cards&page_size=10&page=1&q=&status=$/);
    await page.waitForLoadState('load');
    await expect(page.locator('.project-card')).toHaveCount(1);
  });

  test(`${lang}: pending handover native fallback and note paging keep full counts`, async ({ browser, appURL }) => {
    const context = await browser.newContext({ javaScriptEnabled: false });
    try {
      await context.route('**/*', route => new URL(route.request().url()).origin === appURL ? route.continue() : route.abort());
      const page = await context.newPage();
      await language(page, appURL, lang);
      await page.goto(appURL + '/?view=list&search_scope=all&q=Fixture+note+00');
      await page.locator('.project-note-match').click();
      await expectDeepNote(page);
      await page.goto(appURL + '/projects/1');
      await page.locator('#handover .add-form > summary').click();
      const form = page.locator('#handover .add-form form');
      await form.locator('[name="title"]').fill('Native transfer');
      await submit(form);
      await page.locator('.checklist-filters a').last().click();
      await expect(page).toHaveURL(/checklist=pending/);
      const pager = page.locator('[data-note-page-size]').first();
      await pager.locator('[name="notes_size"]').selectOption('10');
      await submit(pager);
      await expect(page).toHaveURL(/checklist=pending/);
      await expect(page.locator('.note-card')).toHaveCount(10);
      await page.locator('#project-notes [data-note-page]').first().click();
      await expect(page.locator('#project-notes')).toHaveAttribute('data-notes-page', '2');
      await page.locator('#handover .check-button').click();
      await expect(page.locator('#handover .checklist-item')).toHaveCount(0);
      await expect(page.locator('#handover .section-count')).toHaveText('1');
      await page.locator('.checklist-filters a').first().click();
      await expect(page.locator('#handover .checklist-item')).toHaveCount(1);
      await expect(page.locator('#project-notes')).toHaveAttribute('data-notes-page', '2');
      await expect(page.locator('#project-notes')).toHaveAttribute('data-notes-size', '10');
    } finally { await context.close(); }
  });
}

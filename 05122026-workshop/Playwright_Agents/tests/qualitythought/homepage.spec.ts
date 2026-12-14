import { test, expect } from '@playwright/test';

test.describe('1.1. Verify homepage loads with expected core content', () => {
  test('1.1. Verify homepage loads with expected core content', async ({ page }) => {
    // 1. Navigate to https://qualitythought.in/ in a fresh browser context.
    const response = await page.goto('https://qualitythought.in/');

    expect(response).not.toBeNull();
    expect(response!.status()).toBeGreaterThanOrEqual(200);
    expect(response!.status()).toBeLessThan(300);
    await expect(page).toHaveTitle(/Top Software Training Institute|Quality Thought/i);

    const heading = page.getByRole('heading', {
      level: 1,
      name: 'Learn skills. Build expertise. Grow your career.',
      exact: true,
    });
    await expect(heading).toHaveAccessibleName('Learn skills. Build expertise. Grow your career.');

    await expect(
      page.getByText(
        'Expert-led master classes, hands-on workshops, intensive boot camps and hackathons in Hyderabad.',
        { exact: true },
      ),
    ).toBeVisible();

    const masterClassLink = page.getByRole('link', {
      name: 'Join a Free Master Class',
      exact: true,
    });
    await expect(masterClassLink).toBeVisible();
    await expect(masterClassLink).toBeEnabled();

    // 2. Scroll through the homepage from hero to footer.
    const sectionHeadings = [
      page.getByRole('heading', { name: 'Meta rewarded our student ₹10 Lakhs', exact: true }).first(),
      page.getByRole('heading', { name: 'Trending Courses', exact: true }),
      page.getByRole('heading', { name: 'Featured Courses', exact: true }),
      page.getByRole('heading', { name: 'Choose Your Learning Journey', exact: true }),
      page.getByRole('heading', { name: 'Recognized Excellence', exact: true }),
      page.getByRole('heading', { name: 'What Our Students Say On Google', exact: true }),
      page.getByRole('heading', { name: 'Where Our Students Work', exact: true }),
      page.getByRole('heading', { name: 'Learning Portal', exact: true }),
      page.getByRole('heading', { name: 'Talk to Our Experts', exact: true }),
      page.getByRole('heading', { name: 'Connect With Us', exact: true }),
      page.getByRole('heading', { name: 'TRENDING COURSES', exact: true }),
    ];

    const headingTexts = (await page.locator('h1,h2,h3,h4,h5,h6').allTextContents()).map((text) =>
      text.replace(/\s+/g, ' ').trim(),
    );
    const expectedHeadingTexts = [
      'Meta rewarded our student ₹10 Lakhs',
      'Trending Courses',
      'Featured Courses',
      'Choose Your Learning Journey',
      'Recognized Excellence',
      'What Our Students Say On Google',
      'Where Our Students Work',
      'Learning Portal',
      'Talk to Our Experts',
      'Connect With Us',
      'TRENDING COURSES',
    ];
    const headingPositions = expectedHeadingTexts.map((text) => headingTexts.indexOf(text));

    expect(headingPositions.every((position) => position >= 0)).toBeTruthy();
    expect(headingPositions).toEqual([...headingPositions].sort((a, b) => a - b));

    const sectionRects = [];
    for (const locator of sectionHeadings) {
      await locator.scrollIntoViewIfNeeded();
      await expect(locator).toBeVisible();

      const rect = await locator.evaluate((element) => {
        if (!(element instanceof HTMLElement)) {
          return null;
        }

        const bounds = element.getBoundingClientRect();
        return {
          top: bounds.top + window.scrollY,
          bottom: bounds.bottom + window.scrollY,
          width: bounds.width,
          height: bounds.height,
          clientWidth: element.clientWidth,
          scrollWidth: element.scrollWidth,
          clientHeight: element.clientHeight,
          scrollHeight: element.scrollHeight,
        };
      });

      if (!rect) {
        throw new Error('Section heading did not resolve to an HTML element');
      }

      expect(rect.width).toBeGreaterThan(0);
      expect(rect.height).toBeGreaterThan(0);
      expect(rect.scrollWidth).toBeLessThanOrEqual(rect.clientWidth + 1);
      expect(rect.scrollHeight).toBeLessThanOrEqual(rect.clientHeight + 4);
      sectionRects.push(rect);
    }

    const footer = page.locator('footer');
    await footer.scrollIntoViewIfNeeded();
    await expect(footer).toBeVisible();

    const footerRect = await footer.evaluate((element) => {
      if (!(element instanceof HTMLElement)) {
        return null;
      }

      const bounds = element.getBoundingClientRect();
      return {
        top: bounds.top + window.scrollY,
        bottom: bounds.bottom + window.scrollY,
        width: bounds.width,
        height: bounds.height,
      };
    });

    if (!footerRect) {
      throw new Error('Footer did not resolve to an HTML element');
    }

    expect(footerRect.width).toBeGreaterThan(0);
    expect(footerRect.height).toBeGreaterThan(0);

    const allSectionRects = [...sectionRects.slice(0, -1), footerRect];
    for (let index = 1; index < allSectionRects.length; index += 1) {
      expect(allSectionRects[index - 1].bottom).toBeLessThanOrEqual(allSectionRects[index].top);
    }

    const footerHeadingRect = sectionRects[sectionRects.length - 1];
    expect(footerHeadingRect.top).toBeGreaterThanOrEqual(footerRect.top);

    const visibleImages = await page.locator('img:visible').all();
    expect(visibleImages.length).toBeGreaterThan(0);

    for (const image of visibleImages) {
      await expect(image).toBeVisible();
      const box = await image.boundingBox();
      if (!box) {
        throw new Error('Visible image did not have rendered dimensions');
      }

      expect(box.width).toBeGreaterThan(0);
      expect(box.height).toBeGreaterThan(0);

      const status = await image.evaluate((element) => {
        if (!(element instanceof HTMLImageElement)) {
          return null;
        }

        return {
          complete: element.complete,
          naturalWidth: element.naturalWidth,
          naturalHeight: element.naturalHeight,
        };
      });

      if (!status) {
        throw new Error('Visible image did not resolve to an HTMLImageElement');
      }

      if (status.complete) {
        expect(status.naturalWidth).toBeGreaterThan(0);
        expect(status.naturalHeight).toBeGreaterThan(0);
      }
    }

    const visibleIcons = await page.locator('svg:visible').all();
    expect(visibleIcons.length).toBeGreaterThan(0);

    for (const icon of visibleIcons) {
      await expect(icon).toBeVisible();
      const box = await icon.boundingBox();
      if (!box) {
        throw new Error('Visible icon did not have rendered dimensions');
      }

      expect(box.width).toBeGreaterThan(0);
      expect(box.height).toBeGreaterThan(0);
    }
  });
});

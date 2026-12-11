# QualityThought Website Test Plan

## Application Overview

Comprehensive browser test plan for https://qualitythought.in/, covering homepage content, primary navigation, course discovery, learning journey tabs, external actions, promotional popup behavior, trust/social proof, footer links, accessibility, and responsive behavior. Tests assume a fresh browser context and are independent.

## Test Scenarios

### 1. Homepage and primary navigation

**Seed:** `tests/seed.spec.ts`

#### 1.1. Verify homepage loads with expected core content

**File:** `tests/qualitythought/homepage.spec.ts`

**Steps:**
  1. Navigate to https://qualitythought.in/ in a fresh browser context.
    - expect: The page loads successfully with a 2xx response.
    - expect: The title contains “Top Software Training Institute” or equivalent site branding.
    - expect: The H1 reads “Learn skills. Build expertise. Grow your career.”
    - expect: The hero contains the supporting text about expert-led master classes, workshops, boot camps, and hackathons.
    - expect: The “Join a Free Master Class” link is visible and enabled.
  2. Scroll through the homepage from hero to footer.
    - expect: The page displays the main sections in a logical order: announcements, trending courses, featured courses, learning journey, recognition, student reviews, placement information, learning portal, expert contact options, social links, and footer.
    - expect: No section is blank, clipped, or overlapping another section.
    - expect: Images and icons have valid rendered dimensions and no obvious broken-image indicators.

#### 1.2. Verify desktop header navigation menus

**File:** `tests/qualitythought/navigation.spec.ts`

**Steps:**
  1. From the fresh homepage, open each header menu button in turn: Courses, Upcoming Batches, Resources, Our Entities, Branches, and More.
    - expect: Each menu opens on activation and exposes a submenu.
    - expect: The submenu is visually associated with the activated header item.
    - expect: Only one menu is expanded at a time.
    - expect: A menu can be dismissed by activating it again or by pressing Escape.
  2. For each submenu, inspect every visible destination link and activate a representative link.
    - expect: Each destination link has a non-empty accessible name and a valid internal or external URL.
    - expect: Activating the link navigates to the intended destination or opens the expected external page.
    - expect: The target page has a meaningful title/heading and does not show an error page.
  3. Verify the phone link in the header.
    - expect: The phone link is visible and contains +91 9963486280.
    - expect: Its href uses the tel: scheme.
    - expect: Activating it invokes the platform’s phone handling behavior or shows the expected browser prompt.

#### 1.3. Verify navigation and layout on mobile viewport

**File:** `tests/qualitythought/responsive-navigation.spec.ts`

**Steps:**
  1. Set the viewport to a common mobile size, such as 390×844, and navigate to the homepage.
    - expect: The page loads without horizontal overflow.
    - expect: The desktop header navigation is replaced by an accessible mobile menu control.
    - expect: The hero content and primary CTA remain visible and usable.
  2. Open the mobile menu and inspect its items.
    - expect: The menu opens without covering or obscuring the entire page unexpectedly.
    - expect: Courses, Upcoming Batches, Resources, Our Entities, Branches, and More remain reachable.
    - expect: Submenus expand and collapse with clear state changes.
    - expect: The menu closes when the close control or Escape is used.
  3. Navigate to a course link from the mobile menu.
    - expect: The destination opens correctly.
    - expect: The browser can return to the homepage with the Back button.
    - expect: No navigation item is clipped or inaccessible by touch.

### 2. Course discovery and calls to action

**Seed:** `tests/seed.spec.ts`

#### 2.1. Verify trending and featured course detail links

**File:** `tests/qualitythought/course-details.spec.ts`

**Steps:**
  1. On a fresh homepage, locate the Trending Courses section.
    - expect: The section heading is visible.
    - expect: Gen AI Development, Cyber Security, Data Science, and Cloud Data Engineer cards are displayed.
    - expect: Each card shows its course name, tagline, feature list, and a View Course Details link.
  2. Activate each Trending Courses View Course Details link.
    - expect: Each link navigates to the matching course detail page.
    - expect: The destination URL contains the expected course slug: gen-ai, cyber-security-training, data-science-training, or google-cloud-platform-training.
    - expect: The destination page displays a course-specific heading and does not show a 404 or server error.
  3. Return to the homepage and inspect Featured Courses.
    - expect: The section heading is visible.
    - expect: Featured course cards show names, ratings/student counts, and View Course Details links.
    - expect: The cards are not duplicated or blank.
  4. Activate each Featured Courses View Course Details link.
    - expect: Each link navigates to the expected course page for Full Stack Java, Quantum Computing, AI Testing, Advanced Python, Multi-Cloud Engineer, or Playwright.
    - expect: The course-specific page is accessible and renders its primary content.
    - expect: The browser Back button restores the homepage.

#### 2.2. Verify learning journey tabs and keyboard behavior

**File:** `tests/qualitythought/learning-journey.spec.ts`

**Steps:**
  1. Scroll to Choose Your Learning Journey and inspect the tab list.
    - expect: Professional Upskilling is selected initially.
    - expect: Placement Bootcamps, Skill To Job, and Corporate Training are visible as tabs.
    - expect: The tab panel contains content for the selected tab.
  2. Activate each tab using the mouse.
    - expect: The selected tab state changes to the activated tab.
    - expect: The tabpanel name/content updates to match the selected tab.
    - expect: No stale content from the previous tab remains visible.
    - expect: No page error or console exception occurs.
  3. Return focus to Professional Upskilling and use Arrow Right, Arrow Left, Home, and End.
    - expect: Arrow keys move selection between tabs in the expected order.
    - expect: Home selects the first tab and End selects the last tab.
    - expect: The focused tab and selected tab remain synchronized.
    - expect: The tabpanel updates for each selection.

#### 2.3. Verify master class, LMS, and expert contact actions

**File:** `tests/qualitythought/primary-actions.spec.ts`

**Steps:**
  1. From a fresh homepage, activate Join a Free Master Class.
    - expect: The link navigates to the expected master-class destination or opens the expected action.
    - expect: The destination page or popup has a clear title and usable form/action.
    - expect: The URL remains on a valid qualitythought domain or approved external destination.
  2. Activate Login to LMS.
    - expect: The link opens https://learn.qualitythought.in/.
    - expect: The LMS destination loads successfully and shows its login or learning portal interface.
    - expect: No certificate or mixed-content error is shown.
  3. Activate Chat Now, Call Now, Send Mail, and Book Now in separate fresh contexts.
    - expect: Chat Now opens the expected WhatsApp URL with the prefilled Hello message.
    - expect: Call Now uses the tel:+919963486280 link.
    - expect: Send Mail uses the mailto:info@qualitythought.in link.
    - expect: Book Now opens the schedule-demo popup/action.
    - expect: The relevant destination or platform handler is correct and no unexpected navigation occurs.

#### 2.4. Verify scholarship promotion popup behavior

**File:** `tests/qualitythought/promotion-popup.spec.ts`

**Steps:**
  1. Navigate to the homepage in a fresh browser context and wait for the promotion popup.
    - expect: The popup titled “Study with up to 100% off your fee” appears.
    - expect: The popup identifies the offer as Online & offline and lists the five included courses.
    - expect: The Register free and No thanks actions are visible.
  2. Activate Register free.
    - expect: The browser navigates to https://join.qualitythought.in/scholarship-test-2026/.
    - expect: The destination loads successfully and presents the scholarship registration flow.
    - expect: The popup closes before or during navigation.
  3. Open a new fresh context, wait for the popup, and activate No thanks.
    - expect: The popup closes.
    - expect: The homepage remains usable and the current page URL does not change to an external destination.
    - expect: The popup does not immediately reopen during the same session.
  4. Reload the homepage in the same context after dismissing the popup.
    - expect: The popup remains dismissed if the site uses session/persistence behavior.
    - expect: If the site intentionally shows the popup again, the behavior is consistent with its documented frequency policy.
    - expect: No JavaScript error or broken close action occurs.

### 3. Trust, social proof, and footer

**Seed:** `tests/seed.spec.ts`

#### 3.1. Verify student reviews, placements, and metrics

**File:** `tests/qualitythought/social-proof.spec.ts`

**Steps:**
  1. Scroll to What Our Students Say On Google.
    - expect: The review section heading is visible.
    - expect: Multiple review cards are rendered with reviewer name, review text, date, and a read more control where applicable.
    - expect: No review card is empty or clipped.
  2. Activate read more controls and use the review carousel Previous/Next controls.
    - expect: Each read more control reveals additional review text or opens the expected review destination.
    - expect: Previous and Next move the carousel to a different review set.
    - expect: The carousel wraps or disables controls according to the documented end-state.
    - expect: The active review set remains accessible and does not overlap.
  3. Scroll to Where Our Students Work and inspect placement information.
    - expect: The placement section displays recognizable employer logos or names without broken images.
    - expect: The 1000+ Student Placements and ₹6-12 LPA statement is visible.
    - expect: The metrics 500+, ₹12 LPA, ₹6 LPA, and 95% are rendered correctly.

#### 3.2. Verify footer links and external destinations

**File:** `tests/qualitythought/footer.spec.ts`

**Steps:**
  1. Scroll to the footer and inspect all visible link groups.
    - expect: QUALITY THOUGHT links include About Us, Pay Now, Contact Us, and Reviews.
    - expect: TRENDING COURSES links include Data Science with AIML, Full Stack Python, Cybersecurity, AI Testing, and Gen AI.
    - expect: TOP CATEGORIES links include GCP Cloud Data Engineer, Quantum Computing, DevOps Engineer, Testing Tools, and Playwright.
    - expect: DOWNLOAD PROFILE is present and its download action is valid.
    - expect: Legal links include FAQs, Cancellation & Refunds, Privacy Policy, Terms & Conditions, and View Disclaimer.
  2. Activate representative links from each footer group.
    - expect: Internal links navigate to the intended qualitythought page.
    - expect: External social links open the correct Facebook, Instagram, WhatsApp, LinkedIn, YouTube, or Telegram destination.
    - expect: Download profile initiates a valid file download with a non-empty response.
    - expect: Legal and disclaimer links open the expected policy content.
  3. Verify footer social links and current-page links.
    - expect: Every link has a non-empty accessible name.
    - expect: No link points to a blank href or a malformed URL.
    - expect: No footer link results in a 404 or server error.

#### 3.3. Verify accessibility and keyboard operability

**File:** `tests/qualitythought/accessibility.spec.ts`

**Steps:**
  1. Use keyboard-only navigation from the page load.
    - expect: The skip-to-content link becomes visible on focus and moves focus to the main content.
    - expect: Visible interactive elements receive a clear focus indicator.
    - expect: Focus order follows the visual and logical page order.
    - expect: No interactive element is unreachable by keyboard.
  2. Inspect accessible names and semantic structure.
    - expect: The H1 is present once and section headings are structured logically.
    - expect: Buttons expose appropriate names such as Open Courses and Open Upcoming Batches.
    - expect: Links expose meaningful names rather than generic “click here.”
    - expect: Images have appropriate alt text or are marked decorative.
    - expect: The tab interface exposes selected and tabpanel state correctly.
  3. Run an automated accessibility scan on the homepage.
    - expect: No serious or critical violations are reported.
    - expect: Color contrast, labels, landmarks, duplicate IDs, and ARIA state issues are absent or documented as accepted exceptions.

### 4. Reliability and edge cases

**Seed:** `tests/seed.spec.ts`

#### 4.1. Verify graceful handling of failed resources and navigation

**File:** `tests/qualitythought/network-errors.spec.ts`

**Steps:**
  1. Block one non-critical image request and reload the homepage.
    - expect: The page still renders its primary content and navigation.
    - expect: The broken image is handled with an appropriate fallback or alt text.
    - expect: The failure does not prevent course links or CTAs from working.
  2. Block the external WhatsApp, LMS, or scholarship destination and activate the corresponding link.
    - expect: The browser displays a clear network failure or the external site’s error page.
    - expect: The homepage remains stable and does not show a false success state.
    - expect: The user can navigate back without a browser crash.
  3. Repeat a representative course navigation with a slow network.
    - expect: The page remains responsive and shows an appropriate loading state where applicable.
    - expect: The user can still cancel or retry navigation.
    - expect: The destination eventually loads or a clear timeout/error is shown.

#### 4.2. Verify responsive layout across breakpoint sizes

**File:** `tests/qualitythought/responsive-layout.spec.ts`

**Steps:**
  1. Test the homepage at 320×568, 390×844, 768×1024, 1024×768, and 1440×900.
    - expect: The layout adapts at each breakpoint without horizontal page overflow.
    - expect: Header navigation, hero CTA, course cards, tabs, reviews, metrics, contact cards, and footer remain readable.
    - expect: No text overlaps, is clipped, or becomes inaccessible.
    - expect: All images scale proportionally without distortion.
  2. Rotate a mobile viewport from portrait to landscape.
    - expect: The layout reflows without losing content or controls.
    - expect: The mobile menu remains operable.
    - expect: The page does not require horizontal scrolling.

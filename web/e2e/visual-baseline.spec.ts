import {expect,test} from "@playwright/test";

test.beforeEach(async({page})=>{
  await page.goto("/");
  await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
});

test("capture visual baselines",async({page})=>{
  await page.emulateMedia({reducedMotion:"reduce"});

  await page.screenshot({
    path:"test-results/visual-baseline/new-video-landscape.png",
    fullPage:true,
  });
  await page.getByRole("radio",{name:/^Vertical/}).check();
  await page.screenshot({
    path:"test-results/visual-baseline/new-video-vertical.png",
    fullPage:true,
  });
  for(const canvas of ["Square","Portrait","Cinema"]){
    await page.getByRole("radio",{name:new RegExp(`^${canvas}`)}).check();
    await page.screenshot({
      path:`test-results/visual-baseline/new-video-${canvas.toLowerCase()}.png`,
      fullPage:true,
    });
  }

  await page.setViewportSize({width:390,height:844});
  await page.goto("/");
  await page.screenshot({
    path:"test-results/visual-baseline/new-video-mobile.png",
    fullPage:true,
  });
  await page.setViewportSize({width:1440,height:900});

  await page.goto("/setup");
  await expect(page.getByRole("heading",{name:"Set the stage for your stories."})).toBeVisible();
  await page.screenshot({
    path:"test-results/visual-baseline/setup.png",
    fullPage:true,
  });

  await page.goto("/jobs");
  await expect(page.getByRole("heading",{name:"Every idea has a place."})).toBeVisible();
  await page.screenshot({
    path:"test-results/visual-baseline/history.png",
    fullPage:true,
  });

  await page.goto("/");
  await page.getByLabel(/What's your video about/).fill("A running visual baseline story");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByRole("radio",{name:/^Landscape/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByRole("button",{name:"Create video"}).click();
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
  await page.screenshot({
    path:"test-results/visual-baseline/running-job.png",
    fullPage:true,
  });

  await expect(page.getByText("Your story is ready",{exact:true})).toBeVisible();
  await page.screenshot({
    path:"test-results/visual-baseline/succeeded-job.png",
    fullPage:true,
  });

  // The creation page now shows that finished video in its sidebar.
  await page.goto("/");
  await expect(page.getByLabel("Latest video")).toBeVisible();
  await page.screenshot({
    path:"test-results/visual-baseline/new-video-latest.png",
    fullPage:true,
  });
  await page.setViewportSize({width:390,height:844});
  await page.goto("/");
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth)).toBe(true);
  await page.setViewportSize({width:1440,height:900});

  await page.goto("/");
  await page.getByLabel(/What's your video about/).fill("A cancelled visual baseline story");
  await page.getByRole("radio",{name:/10\s*sec/}).check();
  await page.getByLabel(/Background music/).selectOption("none");
  await page.getByRole("button",{name:"Create video"}).click();
  await expect(page).toHaveURL(/\/jobs\/\d{8}-\d{6}_/);
  page.once("dialog",dialog=>dialog.accept());
  await page.getByRole("button",{name:"Cancel"}).click();
  await expect(page.getByText("This attempt was cancelled",{exact:true})).toBeVisible();
  await page.locator(".log-panel summary").click();
  await page.screenshot({
    path:"test-results/visual-baseline/failed-job.png",
    fullPage:true,
  });
});

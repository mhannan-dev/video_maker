import {expect,test} from "@playwright/test";

const sheet={
  title_options:["Supply chains explained","How goods reach you"],
  hook:"How does a product cross the world?",
  script_outline:["Ports move containers","Warehouses sort deliveries"],
  visual_editing_notes:["Show a cargo ship","Cut to a distribution center"],
  thumbnail_idea:"A ship beside a delivery truck",
  description:"A short logistics explainer.",hashtags:["trade","logistics"],cta:"Subscribe for more.",
};
let project={id:"project-youtube-1",sheet,selected_title:sheet.title_options[0],checked_items:[],created_at:"2026-06-01T00:00:00Z",updated_at:"2026-06-01T00:00:00Z"};

test.beforeEach(async({page})=>{
  await page.goto("/");
  await page.getByRole("button",{name:"Continue with local quick login"}).click();
  await expect(page.getByRole("button",{name:"Create video"})).toBeVisible();
  project={...project,checked_items:[]};
  await page.route("**/api/youtube/connection",route=>route.fulfill({json:{connected:true,channel_id:"channel-1",channel_title:"Creator channel",connected_at:"2026-06-01T00:00:00Z"}}));
  await page.route("**/api/youtube/stats",route=>route.fulfill({json:{start_date:"2026-05-05",end_date:"2026-06-01",views:1200,estimatedMinutesWatched:540,watchTimeHours:9,subscribersGained:18,subscribersLost:4,subscriberChange:14}}));
  await page.route("**/api/youtube/videos/recent",route=>route.fulfill({json:{videos:[{id:"vid-1",title:"A recent video",thumbnail:null,published_at:"2026-05-30T00:00:00Z",url:"https://www.youtube.com/watch?v=vid-1",view_count:91}]}}));
  await page.route("**/api/projects",async route=>{
    if(route.request().method()==="GET")return route.fulfill({json:{projects:[project]}});
    if(route.request().method()==="POST"){
      const body=route.request().postDataJSON();
      project={...project,sheet:body,id:"project-youtube-2",selected_title:body.title_options[0],checked_items:[]};
      return route.fulfill({status:201,json:project});
    }
    return route.fulfill({status:405,json:{detail:"Method not allowed"}});
  });
  await page.route("**/api/projects/*",async route=>{
    const update=route.request().postDataJSON();
    project={...project,...update,updated_at:"2026-06-06T00:00:00Z"};
    await route.fulfill({json:project});
  });
});

test("YouTube dashboard shows analytics and recent video performance",async({page})=>{
  await page.goto("/youtube");
  await expect(page.getByRole("heading",{name:"Channel studio"})).toBeVisible();
  await expect(page.getByText("Connected · Creator channel")).toBeVisible();
  await expect(page.getByText("1,200",{exact:true})).toBeVisible();
  await expect(page.getByText("9 hrs",{exact:true})).toBeVisible();
  await expect(page.getByText("+14",{exact:true})).toBeVisible();
  await expect(page.getByRole("link",{name:/A recent video/})).toBeVisible();
  await expect(page.getByText(/refresh_token|access_token|client_secret/i)).toHaveCount(0);
});

test("production sheet, checklist and private upload work through the API proxy",async({page})=>{
  await page.goto("/youtube");
  await page.getByRole("button",{name:"Import JSON sheet"}).click();
  await page.getByLabel("Production sheet JSON").fill(JSON.stringify(sheet));
  const imported=page.waitForResponse(response=>response.url().endsWith("/api/projects")&&response.request().method()==="POST");
  await page.getByRole("button",{name:"Import production sheet"}).click();
  expect((await imported).status()).toBe(201);
  await expect(page.getByText("Supply chains explained").first()).toBeVisible();
  const importedCard=page.locator(".youtube-project-card").first();
  await importedCard.getByRole("button",{name:"Open script"}).click();
  await expect(page.getByRole("region",{name:"Teleprompter script"})).toContainText("Ports move containers");

  const patch=page.waitForResponse(response=>response.url().includes("/api/projects/project-youtube-2")&&response.request().method()==="PATCH");
  await importedCard.getByRole("checkbox",{name:"Show a cargo ship"}).check();
  expect((await patch).status()).toBe(200);

  await page.getByLabel("Title",{exact:true}).fill("Private review copy");
  await page.getByLabel("Rendered video").setInputFiles({name:"render.mp4",mimeType:"video/mp4",buffer:Buffer.from("video bytes")});
  await page.route("**/api/youtube/upload",async route=>{
    const body=route.request().postData()||"";
    expect(body).toContain("privacy_status");
    expect(body).toContain("private");
    expect(body).toContain("Private review copy");
    await route.fulfill({json:{id:"uploaded-1",url:"https://www.youtube.com/watch?v=uploaded-1",privacy_status:"private",upload_status:"uploaded"}});
  });
  const uploaded=page.waitForResponse(response=>response.url().endsWith("/api/youtube/upload"));
  await page.getByRole("button",{name:"Upload video"}).click();
  expect((await uploaded).status()).toBe(200);
  await expect(page.getByRole("link",{name:"Review in YouTube Studio"})).toBeVisible();
});

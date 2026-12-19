import React from "react";
export default {
  id:"sundial",
  slots:{
    action:({save,onInsertInput})=><button type="button" className="sun-dial" onClick={()=>onInsertInput("我观察日影，判断此刻的时辰。")}>日晷 · {save.current_date}</button>
  }
};

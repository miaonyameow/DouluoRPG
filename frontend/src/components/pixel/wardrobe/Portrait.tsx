import { memo, useLayoutEffect, useRef } from "react";
import type { AvatarConfig } from "../../../api/client";
import { toLook, type Layer, type Look } from "./model";
import { compose, sprite, surface } from "./renderer";

type Crop = [number, number, number, number];
const parts: Record<Layer,Crop> = {
  face:[8,7,32,46], outfit:[8,24,32,29], style:[4,1,40,40], mantle:[3,24,42,26], extra:[0,0,48,56]
};
const charms: Crop[] = [[0,0,48,56],[15,19,26,21],[16,23,16,12],[15,11,18,18],
  [16,2,16,15],[14,20,20,20],[24,8,14,14],[9,1,30,22]];
const options: Record<Layer,Crop> = {
  face:[12,5,24,24], outfit:[7,21,34,34], style:[5,0,38,38], extra:[5,0,38,38], mantle:[0,4,48,48]
};

function frame(canvas:HTMLCanvasElement, source:HTMLCanvasElement, [x,y,w,h]:Crop) {
  const ctx=canvas.getContext("2d")!;
  ctx.imageSmoothingEnabled=false;
  ctx.clearRect(0,0,canvas.width,canvas.height);
  const scale=Math.min(canvas.width/w,canvas.height/h);
  const dw=Math.round(w*scale), dh=Math.round(h*scale);
  ctx.drawImage(source,x,y,w,h,Math.floor((canvas.width-dw)/2),Math.floor((canvas.height-dh)/2),dw,dh);
}

export function Portrait({look,part,option,head=false,label}:{
  look:Look; part?:Layer; option?:Layer; head?:boolean; label?:string;
}) {
  const ref=useRef<HTMLCanvasElement>(null);
  useLayoutEffect(()=>{
    const canvas=ref.current!;
    if (part) {
      frame(canvas,sprite(look,part),part==="extra"?charms[look.extra]:parts[part]);
    } else if (option) {
      const model={...look};
      if(option==="face")model.style=7;
      if(option==="outfit")model.mantle=0;
      if(option!=="extra"&&option!=="mantle")model.extra=0;
      frame(canvas,sprite(model),options[option]);
    } else {
      frame(canvas,compose(look),head?[24,0,96,96]:[0,0,144,168]);
    }
  },[look,part,option,head]);
  return <canvas ref={ref} width={part||option||head?96:144} height={part||option||head?96:168}
    aria-hidden={!label} aria-label={label} className="pixel-portrait"/>;
}

export const PixelCameo=memo(function PixelCameo({config}:{config:AvatarConfig}){
  return <Portrait look={toLook(config)} head/>;
});

export const formats=["全身","原尺寸","头像"];
export function exportImage(look:Look,format:number,alpha:boolean){
  const [width,height]=[[576,672],[48,56],[384,384]][format];
  const canvas=surface(width,height);
  const source=alpha?sprite(look):compose(look);
  const n=source.width/48;
  frame(canvas,source,format===2?[8*n,0,32*n,32*n]:[0,0,source.width,source.height]);
  return {url:canvas.toDataURL("image/png"),size:width+" × "+height};
}


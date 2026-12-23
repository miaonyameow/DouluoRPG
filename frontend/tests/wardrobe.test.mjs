import test from 'node:test';
import assert from 'node:assert/strict';
import { NEW_AVATAR, fromLook, groups, inkLook, randomLook, toLook } from '../src/components/pixel/wardrobe/model.ts';

test('All pixel parts and custom colors survive a JSON round trip', ()=>{
  assert.deepEqual(toLook(NEW_AVATAR), inkLook);
  for(const [key,,,names] of groups) {
    names.forEach((_,i)=>{
      const look={...inkLook,[key]:i,hair:'#12038c',charm:'#baddad',boot:'#987123',trim:'#acf034',bg:4};
      const payload=fromLook(look,{...NEW_AVATAR,body_type:'neutral',modKey:'retained'});
      assert.deepEqual(toLook(JSON.parse(JSON.stringify(payload))),look);
      assert.equal(payload.body_type,'neutral');
      assert.equal(payload.modKey,'retained');
    });
  }
});

test('Legacy colors are read without mutating old presets, invalid layers have safe defaults', ()=>{
  const old=Object.freeze({body_type:'feminine',hair_style:'spiky',hair_color:'#DDBB44',outfit_style:'adventurer'});
  const draft=toLook(old);
  assert.equal(draft.hair,'#ddbb44');
  assert.equal(draft.style,3);
  assert.equal(draft.mantle,0);
  assert.equal(old.pixel,undefined);
  assert.deepEqual(toLook({...NEW_AVATAR,pixel:{bg:99,face:-1,mantle:3.5}}),{...inkLook,mantle:0});
});

test('Old presets with a disabled pixel layer keep their saved look', ()=>{
  const old = {...NEW_AVATAR, pixel: Object.freeze({...NEW_AVATAR.pixel, enabled:false, face:4})};
  const look = toLook(old);
  assert.deepEqual(look, {...inkLook, face:4});
  assert.equal(fromLook(look,old).pixel.enabled,true);
  assert.equal(old.pixel.enabled,false);
});

test('Randomizing respects part locks including shared eye color', ()=>{
  for(let i=0;i<40;i++){
    const next=randomLook(inkLook,['style','extra']);
    for (const field of ['style','hair','eye','extra','metal','charm','bg']) assert.equal(next[field],inkLook[field]);
    assert.notEqual(next.outfit,0);
  }
});


// Test-only adapter. Production fetch/metadataLoader remain unmodified.
import production from '../src/worker.js';
import mock from './mock_entry.js';

export default {
  async fetch(request,env,ctx) {
    if(new URL(request.url).pathname==='/native/default-step') {
      env.AI={async run(){
        await env.DB.prepare('INSERT INTO mock_calls(model,request_json) VALUES(?,?)').bind('UNEXPECTED_NATIVE_PATH_CALL','{}').run();
        throw new Error('UnexpectedInferenceAfterCompletedTask');
      }};
      return production.fetch(new Request('http://local/admin/step',{
        method:'POST',headers:{Authorization:'Bearer fixture-secret-32-characters-long-only'},
      }),env,ctx);
    }
    return mock.fetch(request,env,ctx);
  },
};

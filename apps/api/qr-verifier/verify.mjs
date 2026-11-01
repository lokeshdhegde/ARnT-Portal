// Mirror Infosys Wingspan's Linked Data proof path using a pinned issuer key.
import fs from 'node:fs';
import jsigs from 'jsonld-signatures';
import {Ed25519Signature2018} from '@digitalbazaar/ed25519-signature-2018';
import {Ed25519VerificationKey2018} from '@digitalbazaar/ed25519-verification-key-2018';
import security from 'security-context';
const load = name => JSON.parse(fs.readFileSync(new URL(name, import.meta.url)));
const anchor = load('trust-anchor.json');
const contexts = new Map(security.contexts);
contexts.set('https://www.w3.org/2018/credentials/v1', load('credentials-context.json'));
contexts.set('https://www.w3.org/2018/credentials#', load('credentials-context.json'));
contexts.set('https://verify.onwingspan.com/certificate-context.json', load('certificate-context.json'));
const key = await Ed25519VerificationKey2018.from({id:anchor.id,controller:anchor.controller,publicKeyBase58:anchor.publicKeyBase58});
const controller = {'@context':jsigs.SECURITY_CONTEXT_URL,id:anchor.controller,publicKey:[{id:anchor.id,type:'Ed25519VerificationKey2018',controller:anchor.controller}],assertionMethod:[anchor.id]};
const did = {'@context':'https://www.w3.org/ns/did/v1',id:anchor.id,verificationMethod:[{id:anchor.id,type:'Ed25519VerificationKey2018',controller:anchor.controller,publicKeyBase58:anchor.publicKeyBase58}],assertionMethod:[anchor.id]};
const documentLoader = async url => {
 const document = url === anchor.id || url === 'https://example.com/i/india' ? did : contexts.get(url);
 if(!document) throw new Error('Unsupported verification context: '+url);
 return {contextUrl:null,documentUrl:url,document};
};
try {
 const credential=JSON.parse(fs.readFileSync(0,'utf8'));
 if(credential.issuer !== 'did:web:sunbirdrc.dev/vc/skill' || credential.proof?.verificationMethod !== anchor.id || credential.proof?.type !== 'Ed25519Signature2018') throw new Error('Unsupported issuer or proof');
 const result=await jsigs.verify(credential,{suite:new Ed25519Signature2018({key}),purpose:new jsigs.purposes.AssertionProofPurpose({controller}),documentLoader,compactProof:false});
 process.stdout.write(JSON.stringify({verified:result.verified === true,error:result.verified ? null : (result.error?.message || 'Signature verification failed'),key_source:anchor.source}));
} catch(error) {
 process.stdout.write(JSON.stringify({verified:false,error:error.message}));
}

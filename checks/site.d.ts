// What the type check (types.cjs) assumes about elements that a script finds by id, by selector or in an event: they can be a form field, a link
// or a canvas. Without this, every `$('q').value` would be a finding.
interface FoundElement {
  dataset: DOMStringMap; hidden: any; value: any; checked: any; disabled: any; open: any; href: any; src: any; rel: any; content: any; max: any; width: any; height: any;
  getContext(kind: string, options?: any): any;
}
interface Element extends FoundElement {}
interface HTMLElement extends FoundElement {}
interface EventTarget {
  closest(selector: string): Element; matches(selector: string): boolean; id: string; nodeName: string;
  name: any; value: any; checked: any; type: any; rel: any; href: any; src: any;
}

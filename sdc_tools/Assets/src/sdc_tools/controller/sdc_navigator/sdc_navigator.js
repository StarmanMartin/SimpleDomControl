import {AbstractSDC, app, on, trigger, checkIfParamNumberBoolOrString} from 'sdc_client';
import {matchesAllowedPaths} from '../sdc_navigation_client/sdc_navigation_client.js';

const SDC_SUB_DETAIL_CONTROLLER = 'sdc_sub_detail_container';
const SDC_DETAIL_CONTROLLER = 'sdc_detail_view';
const NAV_KEY = 'sdc-nav-key';


/**
 * Root navigation frame of an SDC app: owns the URL, the nested views and the breadcrumb; there is one per page and it is exposed as `window.sdcNav`.
 *
 * - URL scheme: `/~<tag>~<child-tag>~&key=value&...`. Each `~` segment is a controller tag rendered nested inside the previous one; arguments after `~&` are passed to the views as data attributes (`N.key=value` targets only the view at depth `N`, plain `key` applies to the deepest one). Relative paths (`.`, `..`, `*` = keep the current segment at that depth) are resolved against the current path.
 * - An empty path opens the controller named in its `default-controller` argument; a view container with its own `data-default-controller` opens that child automatically.
 * - Links with the class `navigation-links` are handled client-side without page reload; `window.sdcNav.goTo('<path>', {args})` (or triggering the `goTo` event) navigates programmatically. Browser back/forward works.
 * - An unknown tag in the path shows `sdc-error 404` instead of the view. A view whose `allowedPaths` do not match the views in front of it shows `sdc-error 403` ("Not allowed"), e.g. `/~settings` for a view only allowed below `dashboard`. Some containers open their view in a modal; closing the modal navigates back one level.
 * - Every view depth keeps the previously shown view loaded in the background. Navigating to exactly that view again (same tag, same arguments for that depth, same views in front of it, e.g. `/~a` → `/~b` → `/~a`) shows the loaded view again instead of loading a new one; nothing is fetched and its state is kept. The view's `onReopen()` is called if it has one; views with `contentReload = true` and views that set `this.navReuse = false` in their constructor are always loaded fresh.
 * - Links marked as login-only/logout-only are shown or hidden depending on whether a user is logged in; the `login`/`logout` events reload the whole page.
 *
 * @ai-hidden
 */
export class SdcNavigatorController extends AbstractSDC {

  constructor() {
    super();
    this.contentUrl = "/sdc_view/sdc_tools/sdc_navigator"; //<sdc-navigator></sdc-navigator>
    this._setup();
    /**
     * Events is an array of dom events.
     * The pattern is {'event': {'dom_selector': handler}}
     * Uncommend the following line to add events;
     */
    this.events.unshift({
      'click': {
        '.navigation-links': function (btn, ev) {
          ev.preventDefault();
          // noinspection JSPotentiallyInvalidUsageOfClassThis
          this.onNavLink(btn, ev);
        }
      }
    });
  }

  _setup() {

    this._isLoggedIn = false;
    this._history_path = [];
    this._breadcrumb = [];
    this._activeContorller = [];
    this._history_idx = 0;
    this._origin_target = [];
    this._$detail_view_container = [];
    this._default_controller = null;
    this._previous_args = [];

    this._is_processing = false;
    this._process_queue = [];
    this._current_process = null;
    this._redirectAfterCurrentProcess = null;

    this._non_controller_path_prefix = '/';
    this._menu_id = 0;
  }

  //-------------------------------------------------//
  // Lifecycle handler                               //
  // - onLoad (DOM not set)                          //
  // - willShow  (DOM set)                           //
  // - onRefresh  (recalled on reload)              //
  //-------------------------------------------------//
  // - onRemove                                      //
  //-------------------------------------------------//

  onInitNav({ defaultController }) {
    this._default_controller = defaultController;
  }

  onLoad($html) {
    this.onInitNav(this.params);
    on('onNavLink', this);
    on('onNavigateToController', this);
    on('_RedirectOnView', this);
    on('goTo', this);
    on('changeMenu', this);
    on('navigateToPage', this);
    on('navLoaded', this);
    on('login', this);
    on('logout', this);

    $html.find('.main-nav-import-container').append(this.$container.html());
    this._isLoggedIn = $html.data('user');
    return super.onLoad($html);
  }

  willShow() {
    let self = this;
    $(window).resize(function () {
      trigger('_onResize', self);
    });
    this._setupButton();
    let data = this._handleUrl(window.location.pathname);
    history.replaceState(data, '', data.url, data);
    window.sdcNav = this;
    return super.willShow();
  }

  onRefresh() {
    return super.onRefresh();
  }

  get activeController() {
    return this._activeContorller;
  }

  get default_controller() {
    if (!this._default_controller) {
      console.error(`Set the property data-default-controller in < ${this.tagName}> (tag name of the default controller)`);
      return '';
    }

    return this._default_controller;
  }


  /** Event Handler **/
  onNavLink($btn, ev) {
    if (ev) {
      ev.preventDefault();
    }


    this.goTo($($btn).attr('href'));
  }

  goTo(controller_path_as_array, args = null) {
    controller_path_as_array = this._prepareUrl(controller_path_as_array);
    return this.onNavigateToController(controller_path_as_array, args);
  }

  onNavigateToController(controller_path_as_array, args = null) {
    if (Array.isArray(controller_path_as_array)) {
      controller_path_as_array = controller_path_as_array.join('~')
    }
    if (args) {
      if (Array.isArray(args)) {
        args = args.join('&')
      } else if (typeof args === 'object') {
        const args_list = [];
        for (const [key, value] of Object.entries(args)) {
          args_list.push(`${key}=${value}`);
        }
        args = args_list.join('&')
      }
      controller_path_as_array += '~&' + args
    }

    this._pushState(controller_path_as_array);
  }

  navigateToPage(target, args, _state) {
    this._current_process = [target, args];
    _state && this._updateButton(_state.buttonSelector);
    this._is_processing = true;
    this._origin_target = target;
    let viewObj = this._getSubViewObj(args);
    this._previous_args = args;
    if (viewObj.container.container.data('modal')) {
      if (!this._currentModal) {

        this._currentModal = new Modal(viewObj.container.empty_container.closest(viewObj.container.container.data('modal'))[0], {
          keyboard: false
        });
        this._currentModal.show();
        this._currentModal.off = () => {
          this.addEvent('hide.bs.modal', viewObj.container.container.data('modal'), () => {
          });
        };
        const new_target = '/' + '~*'.repeat(viewObj.idx);
        this.addEvent('hide.bs.modal', viewObj.container.container.data('modal'), () => {
          this._currentModal.off();
          this.onNavigateToController(new_target);
        });
      }
    } else if (this._currentModal) {
      this._currentModal.off();
      this._currentModal.hide();
      this._currentModal = null;
    }
    if (viewObj.isBack) {
      viewObj.container.active_sub_container.removeClass('active loading');
      viewObj.container.empty_container.addClass('empty').removeClass('active loading');
      viewObj.container.active_container.addClass('active').removeClass('empty loading');
      viewObj.container.deeper_sub_container.safeEmpty().removeClass('empty loading');
      let controller = app.getController(viewObj.container.active_container.find('> ._sdc_controller_'));
      this._manageDefault(viewObj.container.active_container);
      if (typeof controller.onBack === 'function') {
        controller.onBack();
      }
      this._is_processing = false;
      this._updateBreadcrumb();
      this._checkProcessQueue(controller);
      this.refresh();
      return;
    }

    const viewArgs = this._viewArgs(args, viewObj.idx);
    const navKey = this._navKey(viewObj.target, viewArgs);
    // Requesting the view that is already shown reloads it; only the hidden, previously shown view is reused.
    if (viewObj.container.active_container.data(NAV_KEY) !== navKey
      && this._reopenCachedView(viewObj.container.empty_container, navKey)) {
      return;
    }

    viewObj.container.empty_container.addClass('loading');
    viewObj.container.active_sub_container.addClass('loading');
    viewObj.container.active_container.addClass('loading');

    let $newElement = $(`<${viewObj.target}_sdc-navigation-client></${viewObj.target}_sdc-navigation-client>`);

    for (const [data_key, value] of Object.entries(viewArgs)) {
      $newElement.data(data_key, value);
    }

    viewObj.container.empty_container.safeEmpty().append($newElement).data(NAV_KEY, navKey);

    this.refresh();
    this.find('.header-loading').addClass('active');
    if (!$newElement.hasClass("_sdc_controller_")) {
      viewObj.container.empty_container.removeData(NAV_KEY).empty().append(`<sdc-error_sdc-navigation-client data-code="${404}"></sdc-error_sdc-navigation-client>`);
      this.refresh();

    }
  }

  navLoaded(controller) {
    let idx = this._history_path.length - 1;
    if (this._showNotAllowed(controller, idx)) {
      return;
    }
    let last_view_array = this._preparedLastViewContainer(idx);
    last_view_array.active_container.removeClass('active loading').addClass('empty');
    last_view_array.active_sub_container.removeClass('active loading');
    last_view_array.empty_container.addClass('active').removeClass('empty loading');
    last_view_array.deeper_sub_container.safeEmpty().removeClass('empty loading');
    this._breadcrumb.splice(idx);
    this._activeContorller.splice(idx);
    this._is_processing = false;
    $('.tooltip.fade.show').remove();
    this._breadcrumb[idx] = controller.controller_name();
    this._activeContorller[idx] = controller;
    controller._navController = new WeakRef(this);
    if (controller.autoRedirect || this._redirectAfterCurrentProcess) {
      this._checkProcessQueue(controller);
    } else if (this._origin_target.length !== this._history_path.length) {
      if (this._current_process) this.navigateToPage(this._current_process[0], this._current_process[1]);
    } else {
      this._updateBreadcrumb();
      if (!this._manageDefault(last_view_array.empty_container)) {
        this._checkProcessQueue(controller);
      }
      setTimeout(() => {
        this.$container.find('.header-loading').removeClass('active');
      }, 100);
    }
  }

  /**
   * Checks the ``allowedPaths`` of a loaded view against the views in front of it (the branch). If they do not
   * match, the view (still hidden in its loading container) is replaced by ``sdc-error 403`` with a "Not allowed"
   * text, whose own navLoaded then shows it.
   *
   * @param {AbstractSDC} controller - the loaded view
   * @param {number} idx - its depth in ``_history_path``
   * @return {boolean} true if the view was replaced
   */
  _showNotAllowed(controller, idx) {
    const branch = this._history_path.slice(0, idx);
    if (matchesAllowedPaths(controller.allowedPaths, branch)) {
      return false;
    }
    const tag = this._history_path[idx];
    const at = `/~${this._history_path.slice(0, idx + 1).join('~')}`;
    console.error(`<${tag}> is not allowed at ${at}; allowedPaths: ${JSON.stringify(controller.allowedPaths)}`);
    const $message = $('<p class="sdc-not-allowed"></p>').text(`Not allowed: ${tag} cannot be opened at ${at}.`);
    const $error = $('<sdc-error_sdc-navigation-client data-code="403"></sdc-error_sdc-navigation-client>')
      .append($message);
    this._preparedLastViewContainer(idx).empty_container.removeData(NAV_KEY).safeEmpty().append($error);
    this.refresh();
    return true;
  }

  /**
   * The arguments of ``args`` that apply to the view at depth ``idx`` (plain keys and ``<idx + 1>.key``), keyed by
   * their data-attribute name (``fooBar`` → ``foo-bar``).
   *
   * @param {Object} args - all navigation arguments
   * @param {number} idx - depth of the view
   * @return {Object}
   */
  _viewArgs(args, idx) {
    const viewArgs = {};
    for (let [key, value] of Object.entries(args)) {
      const controller_key = key.split('.');
      key = controller_key.at(-1);
      if (controller_key.length === 1 || parseInt(controller_key[0]) === idx + 1) {
        viewArgs[key.replace(/([A-Z])/g, (group) => '-' + group.toLowerCase())] = value;
      }
    }
    return viewArgs;
  }

  /**
   * Identity of a view in a container: its tag and its arguments. The views in front of it need not be part of
   * it: the containers of a depth live inside the view of the depth before.
   */
  _navKey(target, viewArgs) {
    const sorted = Object.keys(viewArgs).sort().map((key) => [key, viewArgs[key]]);
    return `${target}|${JSON.stringify(sorted)}`;
  }

  /**
   * Shows the view that is still loaded in the hidden container (the previously shown view of this depth) instead
   * of loading a new one, if it is exactly the requested view.
   *
   * @param {jQuery} $container - the hidden ("empty") container of the depth
   * @param {string} navKey - the identity of the requested view (see ``_navKey``)
   * @return {boolean} true if the loaded view was shown again
   */
  _reopenCachedView($container, navKey) {
    if ($container.data(NAV_KEY) !== navKey) {
      return false;
    }
    const controller = app.getController($container.find('> ._sdc_controller_'));
    if (!controller || controller.navReuse === false || typeof controller.confirmPageLoaded !== 'function') {
      return false;
    }
    // A view whose content did not load (an sdc-error from the server, a redirect) or whose content must be
    // fetched every time (contentReload) is loaded again.
    if (!controller._onLoadDone || controller.contentReload) {
      return false;
    }
    if (typeof controller.onReopen === 'function') {
      controller.onReopen();
    }
    // Like a fresh load: navLoaded swaps the containers, updates the breadcrumb and opens default children.
    controller.confirmPageLoaded();
    return true;
  }

  _prepareUrl(controller_path_as_array) {
    if (Array.isArray(controller_path_as_array)) {
      if (controller_path_as_array.length === 0 || !['.', '..', ''].includes(controller_path_as_array[0])) {
        controller_path_as_array.unshift('');
      }
      controller_path_as_array = controller_path_as_array.join('~');
    }

    let c_list = controller_path_as_array.split('~').map((x) => x.split('/')).flat().filter((x, i) => i < 1 || x.length > 0);
    if (!c_list[0].startsWith('.') && c_list[0] !== '*' && c_list[0] !== '') {
      for (let i = 0; i < this._history_path.length; ++i) {
        c_list.unshift('*');
      }
      c_list.unshift('');
    }

    return c_list.join('~').split('~~').join('~');
  }

  _checkProcessQueue(controller) {
    this._current_process = null;
    if (this._redirectAfterCurrentProcess || controller.autoRedirect) {
      if(controller.autoRedirect) {
        this._RedirectOnView(controller.autoRedirect);
        controller.autoRedirect = null;
      }

      const temp = this._redirectAfterCurrentProcess;
      this._redirectAfterCurrentProcess = null;
      this.goTo(temp);
    } else {
      let next = this._process_queue.shift();
      if (next) this._pushState(next[0], next[1]);
    }

  }

  _RedirectOnView($btn) {
    let newNextLink = Array(this._history_path.length).fill('~*').join('');
    let {href} = this._handleUrl(newNextLink);
    this._redirectAfterCurrentProcess = $($btn).attr('href').replace('next=..', `next=${href}`);
  }

  _updateBreadcrumb() {
    this._breadcrumb.splice(this._history_path.length);
    this._activeContorller.splice(this._history_path.length);
    const $breadcrumbs = this.find('.breadcrumb');
    const self = this;
    $breadcrumbs.each(function () {
      const $breadcrumb = $(this);
      $breadcrumb.safeEmpty();
      let idx = $breadcrumb.data('offset');
      idx = idx ? parseInt(idx) : 0;
      const b_length = self._breadcrumb.length - idx - 1;
      let href = [];
      if (b_length > 0) {
        href = Array(self._breadcrumb.length - idx - 1).fill('..');
      }
      for (let i = idx; i < self._breadcrumb.length - 1; ++i) {
        $breadcrumb.append(`<li class="breadcrumb-item"><a class="navigation-links" href="${href.join('~')}">${self._breadcrumb[i]}</a></li>`);
        href.pop();
      }

      $breadcrumb.append(`<li class="breadcrumb-item">${self._breadcrumb.at(-1)}</li>`);
    });
  }

  /** Private functions **/

  _preparedLastViewContainer() {
    let $container = this._$detail_view_container.at(-1);
    const idx = (this._$detail_view_container.length - 1);
    if ($container.length === 0) console.error(`sdc-navigation only works if you have a <div class="${SDC_DETAIL_CONTROLLER}"></div>`);

    if (!$container.hasClass(`prepared`)) $container.addClass(`prepared`).safeEmpty();
    if (!$container.hasClass(`prepared${idx}`)) {
      $container.addClass(`prepared${idx}`)
        .append(`<div data-nav-idx="${idx}" class="${SDC_SUB_DETAIL_CONTROLLER} ${idx}_${SDC_SUB_DETAIL_CONTROLLER} empty"></div>`)
        .append(`<div data-nav-idx="${idx}" class="${SDC_SUB_DETAIL_CONTROLLER} ${idx}_${SDC_SUB_DETAIL_CONTROLLER} active"></div>`);
    }
    let $active_container = $container.find(`> .${idx}_${SDC_SUB_DETAIL_CONTROLLER}`).eq(1);
    let $empty_container = $container.find(`> .${idx}_${SDC_SUB_DETAIL_CONTROLLER}`).first();
    if (!$empty_container.hasClass('empty')) {
      [$empty_container, $active_container] = [$active_container, $empty_container];
    }
    return {
      container: $container,
      empty_container: $empty_container,
      active_container: $active_container,
      active_sub_container: $container.find(`.${SDC_SUB_DETAIL_CONTROLLER}.active`).filter(function () {
        return parseInt($(this).data('nav-idx')) !== idx;
      }),
      deeper_sub_container: $container.find(`.${SDC_SUB_DETAIL_CONTROLLER}`).filter(function () {
        return parseInt($(this).data('nav-idx')) > idx;
      })
    };
  }

  _getViewContainer(idx = 0) {

    if (this._$detail_view_container.length === 0) {
      this._$detail_view_container.push(this.find(`.${SDC_DETAIL_CONTROLLER}`));
    }

    this._$detail_view_container.splice(idx + 1).map($x => $x.addClass('sdc_nav_to_remove').find(`> .${SDC_SUB_DETAIL_CONTROLLER}`).addClass('loading'));
    let $last_detail_container = this._preparedLastViewContainer();

    if (this._$detail_view_container.length !== idx + 1) {
      let $next_detail_view = $last_detail_container.active_container.find(`.${SDC_DETAIL_CONTROLLER}`);
      if ($next_detail_view.length !== 0) {
        this._$detail_view_container.push($next_detail_view.first());
      } else {
        this._$detail_view_container.push(this._$detail_view_container.at(-1));
      }

      $last_detail_container = this._preparedLastViewContainer();
    }


    return $last_detail_container;
  }

  _getSubViewObj(args) {
    const target = this._origin_target;
    let idx = 0;
    let isBack = false;
    while (idx < Math.min(target.length, this._history_path.length)
    && target[idx] === this._history_path[idx]) {
      idx++;
    }

    if (idx >= target.length && target[idx - 1] === this._history_path[idx - 1]) {
      idx = target.length - 1;
      isBack = target.length < this._history_path.length && _.isMatch(this._previous_args, args);
      this._history_path = [...target];
    } else if (idx >= target.length) {
      idx = target.length - 1;
      this._history_path = [...target];
    } else {
      this._history_path = [...target].slice(0, idx + 1);
    }

    let container = this._getViewContainer(idx);

    return {
      idx: idx,
      container: container,
      target: target[idx],
      isBack: isBack
    };
  }

  changeMenu(menu_id) {
    if (menu_id > 0 && this._menu_id !== menu_id) {
      this._menu_id = menu_id;
      this.find('.nav-menu-set').removeClass('active');
      this.find(`.nav-menu-set.menu-${menu_id}`).addClass('active');
    }
  }

  _setupButton() {
    let self = this;
    this.find('.navigation-links').each(function () {
      let $button = $(this);
      if (!this.hasAttribute('href')) {
        return;
      }
      if (!$button.hasClass(`_link-done`)) {
        $button.data('_origin_href', self._prepareUrl($button.attr('href')));
        $button.addClass(`_link-done`);
      }
      $button.addClass(`_link-done`);

      let data = self._handleUrl($button.data('_origin_href'));
      $button.attr('href', data.href);
      $button.addClass(`nav-family-${data.path.at(-1)}`);
    });
  }

  _updateButton(button_selector) {
    let $button;
    if (button_selector) {
      this._currentButton = button_selector;
    }

    $button = this.find(this._currentButton.join(', '));


    if ($button) {
      this.find('.navigation-links').removeClass('active');
      $button.addClass('active');
    }

    if (this._isLoggedIn) {
      this.find('.navigation-links.only-logged-in').show();
      this.find('.navigation-links.only-logged-out').hide();
    } else {
      this.find('.navigation-links.only-logged-in').hide();
      this.find('.navigation-links.only-logged-out').show();
    }

    return $button;
  }

  _handleUrl(location_path_str) {
    let args_idx = location_path_str.match(/[&?]/);
    let args, path_array;
    if (args_idx) {
      args = location_path_str.substring(args_idx.index + 1);
      path_array = location_path_str.substring(0, args_idx.index).split(/[~]/);
    } else {
      path_array = location_path_str.split(/[~]/);
      args = '';
    }

    let last_path_array;
    let kept_args = 0;
    if (location_path_str.startsWith('.')) {
      last_path_array = [...this._history_path];
    } else {
      kept_args = -1;
      this._non_controller_path_prefix = path_array.shift();
      if (this._non_controller_path_prefix === '') this._non_controller_path_prefix = '/'
      last_path_array = [];
    }

    for (let path_elem of path_array) {
      if (path_elem === '..') {
        last_path_array.pop();
      } else if (path_elem === '*') {
        if (this._history_path.length > last_path_array.length) {
          last_path_array.push(this._history_path[last_path_array.length])
        }
      } else if (path_elem !== '.' && path_elem !== '') {
        last_path_array.push(path_elem);
      }
    }

    if (path_array.length !== 0 && path_array.at(-1) !== last_path_array.at(-1)) {
      kept_args = 0;
    }

    if (last_path_array.length === 0 && this.default_controller !== '') {
      return this._handleUrl(`~${this.default_controller}`);
    }

    location_path_str = this._non_controller_path_prefix + "~" + last_path_array.join('~');
    args = this._parseArgs(args, last_path_array.length);
    let all_args_as_str = [];
    kept_args += last_path_array.length

    for (const [key, value] of Object.entries(this._previous_args)) {
      let key_controller = key.split('.');
      if (!args.hasOwnProperty(key) &&
        (key_controller.length === 1 || parseInt(key_controller[0]) <= kept_args)) {
        args[key] = value;
      }
    }
    for (const [key, value] of Object.entries(args)) {
      all_args_as_str.push(`${key}=${value}`);
    }
    if (all_args_as_str.length > 0) {
      location_path_str += '~&' + all_args_as_str.join('&');
    }


    let url = `${window.location.protocol}//${window.location.host}${location_path_str}`;

    let button_selector = last_path_array.map((c) => `.navigation-links.nav-family-${c}`);

    return {
      contentName: last_path_array.at(-1),
      args: args,
      path: last_path_array,
      buttonSelector: button_selector,
      url: url,
      href: location_path_str
    }

  }

  _parseArgs(args, target = null) {
    if (!args || args === '') {
      return {}
    }
    let route_args = {};
    let route_args_temp = args.split('&');
    for (var i = 0; i < route_args_temp.length; i++) {
      let keyValue = route_args_temp[i].split('=');
      let key = keyValue.shift();
      if (target && key.split('.').length < 2) {
        key = `${target}.${key}`;
      }
      let value = keyValue.join('=');
      if (route_args.hasOwnProperty(key)) {
        console.error("Duplication of url params: " + key)
      }

      route_args[key] = checkIfParamNumberBoolOrString(decodeURIComponent(value));
    }

    return route_args;
  }

  _manageDefault(container) {
    const $sub_container = container.find(`.${SDC_DETAIL_CONTROLLER}`);
    const df = $sub_container.data('default-controller');
    if (df) {
      this._pushState(`.~${df}`, true);
      return true;
    }

    return false;
  }

  _pushState(url, commit = true) {
    if (this._is_processing) {
      this._process_queue.push([url, commit]);
      return;
    }

    let state = this._handleUrl(url);
    if (commit) {
      history.pushState(state, "", state.url);
    } else {
      this.navigateToPage(state.path, state.args, state);
    }
  }

  login() {
    location.reload();
  }

  logout() {
    this.login();
  }

}

app.register(SdcNavigatorController);


(function (history) {
  function updateStateFunc(state_function_name) {
    let state_function = history[state_function_name];
    history[state_function_name] = function (state, unused, urlNew) {
      let state_args = Array.apply(null, arguments);
      if (typeof history['on' + state_function_name.toLowerCase()] === "function") {
        history['on' + state_function_name.toLowerCase()]({state: state});
      }

      trigger.apply(app.events, ['navigateToPage', state.path, state.args, state]);
      if (typeof state_function !== 'function') {
        return;
      }

      return state_function.apply(history, state_args);
    };
  }

  updateStateFunc('replaceState');
  updateStateFunc('pushState');
  updateStateFunc('popState');

  window.onpopstate = function (event) {
    history.popState(event.state);
  };
})(window.history);
